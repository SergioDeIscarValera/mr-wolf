"""The picture of a page as its browser draws it: one each time the page changes, and none
while it stands still."""

import asyncio
import base64
from collections import deque
from collections.abc import Callable
from typing import Any

from wolf_api.browser import Cdp

# Text is sharp at the first. The second is for a page that moves, which nobody reads: it takes
# two thirds of the room on the way.
SHARP, LIGHT = 80, 45
# How long a page may take to answer. One held by a dialog, or busy, may never do.
ANSWERS_WITHIN = 2


class Pictures:
    """The pictures of one page. The browser sends each one without being asked, and stops
    after a few until it is told, with `more`, that they were taken: it draws no faster than
    they are looked at."""

    def __init__(self, page: Cdp, came: Callable[[], None]) -> None:
        self._page, self._came = page, came
        # None is wider or higher than this.
        self.most: tuple[int, int] | None = None
        self._latest: dict[str, Any] | None = None
        # The ones the browser waits to be told about.
        self._owed: deque[int] = deque()
        # Whether it may have skipped one while it waited, the last one maybe: nothing it sent
        # shows then how the page was left.
        self.skipped = False
        # Whether nothing came since they were started: not even the page as it is.
        self.silent = True
        # Whether the page moves faster than it is looked at, as far as is known, and whether
        # the pictures are light ones for it.
        self._moves = self._light = False
        # Behind another tab a page is not drawn: it is looked at instead.
        self.behind = False
        self._taken = ""
        # The part of the page the last picture shows, in the pixels of the page.
        self.size = (0.0, 0.0)
        page.heard = self._hear

    async def ask(self, method: str, **params: Any) -> dict[str, Any]:
        return await asyncio.wait_for(self._page.call(method, **params), ANSWERS_WITHIN)

    async def start(self, light: bool = False) -> None:
        """Starts them, or starts them again: the first one is the page as it is now."""
        await self.stop()
        self._light, self.silent = light, True
        how: dict[str, Any] = {"format": "jpeg", "quality": LIGHT if light else SHARP}
        if self.most:
            how["maxWidth"], how["maxHeight"] = self.most
        await self.ask("Page.startScreencast", **how)

    async def stop(self) -> None:
        await self.ask("Page.stopScreencast")
        self._owed.clear()
        self._latest, self.skipped = None, False

    async def take(self) -> bytes | None:
        """The last picture that came, or nothing when it is the one taken before."""
        latest, self._latest = self._latest, None
        if latest is not None:
            shown = latest["metadata"]
            self.size = (shown["deviceWidth"], shown["deviceHeight"])
        if self.behind:
            latest = await self.ask("Page.captureScreenshot", format="jpeg", quality=SHARP)
        if latest is None:
            return None
        if latest["data"] == self._taken:
            self._moves = False
            return None
        self._taken = latest["data"]
        return base64.b64decode(self._taken)

    async def hold(self) -> bool:
        """Stops them until they are started again, when the page moves faster than it is looked
        at: the browser would go on drawing for nobody. Says whether it did."""
        self._moves = self._moves or self.skipped
        if not self._moves or self.behind:
            return False
        await self.stop()
        return True

    async def more(self) -> None:
        """Lets the browser send one more, a light one when they come one after another."""
        if self.skipped and not self._light and not self.behind:
            await self.start(light=True)
        elif self._owed:
            await self._page.post("Page.screencastFrameAck", sessionId=self._owed.popleft())

    def _hear(self, method: str, params: dict[str, Any]) -> None:
        self.silent = self.silent and not method.startswith("Page.screencast")
        if method == "Page.screencastFrame":
            self._owed.append(params["sessionId"])
            self.skipped = self.skipped or len(self._owed) > 1
            self._latest = params
            self._came()
        elif method == "Page.screencastVisibilityChanged":
            # In front again: what it sent while behind does not show how the page is now.
            self.skipped = self.skipped or (self.behind and params["visible"])
            self.behind = not params["visible"]
            self._came()
