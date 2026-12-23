"""What the pages of the browser ask with windows of their own, heard as they do."""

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
        # What each page asks now, by its tab.
        self.asking: dict[str, BrowserDialog] = {}

    async def listen(self, tab: str, url: str) -> None:
        def said(method: str, params: dict[str, Any]) -> None:
            if method == "Page.javascriptDialogOpening":
                kind, text = params["type"], params.get("defaultPrompt", "")
                asked = BrowserDialog(kind=kind, message=params["message"], text=text)
                self.asking[tab] = asked
            elif method == "Page.javascriptDialogClosed":
                self.asking.pop(tab, None)
            else:
                return
            self._changed()

        # A page gone before it was listened to asks nothing.
        with contextlib.suppress(ApiError, OSError):
            self._links[tab] = page = await Cdp.open(url)
            page.heard = said
            try:
                await page.call("Page.enable")
                await page.gone.wait()
            finally:
                del self._links[tab]
                self.asking.pop(tab, None)
                self._changed()
                await page.close()

    async def answer(self, tab: str, accept: bool, text: str) -> None:
        if tab in self.asking:
            how = {"accept": accept, "promptText": text}
            await self._links[tab].post("Page.handleJavaScriptDialog", **how)
