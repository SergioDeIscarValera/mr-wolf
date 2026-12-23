"""What the pages of the browser say by themselves: that they load, and what they ask."""

import contextlib
from collections.abc import Callable
from typing import Any

from wolf_api.cdp import Cdp
from wolf_api.errors import ApiError
from wolf_contracts.api import BrowserDialog


class Pages:
    """Listens to each page from when it opens until it is gone. One that asks something
    stands still until it is answered, and takes no answer from a connection that came later."""

    def __init__(self, changed: Callable[[], None]) -> None:
        self._changed = changed
        self._links: dict[str, Cdp] = {}
        # Every tab, in the order they were opened, and those that load.
        self.tabs: list[str] = []
        self.loading: set[str] = set()
        # What each page asks now, by its tab.
        self.asking: dict[str, BrowserDialog] = {}

    async def listen(self, tab: str, url: str) -> None:
        def said(method: str, params: dict[str, Any]) -> None:
            # Its frames load too, which is not the page doing it.
            own = tab in (params.get("frameId"), params.get("frame", {}).get("id"))
            if method == "Page.javascriptDialogOpening":
                kind, text = params["type"], params.get("defaultPrompt", "")
                asked = BrowserDialog(kind=kind, message=params["message"], text=text)
                self.asking[tab] = asked
            elif method == "Page.javascriptDialogClosed":
                self.asking.pop(tab, None)
            elif own and (
                method == "Page.frameStartedLoading"
                # One that opened on its way somewhere started before it was listened to: it is
                # known once it gets there. One brought back whole says so once it is done.
                or (method == "Page.frameNavigated" and params.get("type") == "Navigation")
            ):
                self.loading.add(tab)
            elif method == "Page.frameStoppedLoading" and own:
                self.loading.discard(tab)
            else:
                return
            self._changed()

        self.tabs.append(tab)
        self._changed()
        try:
            # A page gone before it was listened to says nothing.
            with contextlib.suppress(ApiError, OSError):
                self._links[tab] = page = await Cdp.open(url)
                page.heard = said
                try:
                    await page.call("Page.enable")
                    await page.gone.wait()
                finally:
                    await page.close()
        finally:
            self.tabs.remove(tab)
            self._links.pop(tab, None)
            self.loading.discard(tab)
            self.asking.pop(tab, None)
            self._changed()

    async def answer(self, tab: str, accept: bool, text: str) -> None:
        if tab in self.asking:
            how = {"accept": accept, "promptText": text}
            await self._links[tab].post("Page.handleJavaScriptDialog", **how)
