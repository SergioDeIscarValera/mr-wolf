"""The browser of this machine in a chat: its picture going out, a hand on it coming in."""

import asyncio
import base64
import contextlib
import logging
from typing import Any

from fastapi import APIRouter, Depends, WebSocket
from pydantic import ValidationError

from wolf_api.browser import Cdp, ManagedBrowser
from wolf_api.context import Context, Wolf, require_login
from wolf_api.errors import ApiError
from wolf_contracts.api import (
    BROWSER_INPUT,
    BrowserInput,
    BrowserState,
    BrowserTab,
    CloseTab,
    Go,
    Key,
    Pointer,
    ShowTab,
    TypeText,
    Wheel,
)

router = APIRouter(dependencies=[Depends(require_login)])
log = logging.getLogger(__name__)
NO_BROWSER = 4404
# A picture this often at most, and only when it is not the one already sent.
EVERY = 0.1
# How long a picture may take: a tab that is not being drawn never answers.
PICTURE_WITHIN = 2
POINTER = {"move": "mouseMoved", "down": "mousePressed", "up": "mouseReleased"}
HISTORY = {"back": "history.back()", "forward": "history.forward()"}


def free(wolf: Context) -> bool:
    """Whether a person may drive the browser: not while a session is at work on it. One that
    stopped to ask something is not at work."""
    own = wolf.settings.default_browser
    return not any(
        session.state == "busy" and not session.info.waiting and session.info.browser == own
        for session in wolf.registry.all()
    )


class Viewing:
    """One viewer of the browser: the tab they look at and the connection to it."""

    def __init__(self, browser: ManagedBrowser) -> None:
        self._browser = browser
        self.tab = ""
        self.size = (0, 0)
        self._page: Cdp | None = None
        # Whether the viewer chose the tab themselves: then it is not changed under them.
        self._picked = False

    async def page(self) -> Cdp:
        if self._page is None:
            self._page = await self._browser.attach(self.tab)
        return self._page

    async def show(self, tab: str) -> None:
        """Turns to another tab. The connection to the one before is let go."""
        if tab != self.tab:
            await self.leave()
            self.tab = tab

    async def leave(self) -> None:
        page, self._page = self._page, None
        if page is not None:
            with contextlib.suppress(Exception):
                await page.close()

    async def state(self, control: bool) -> BrowserState:
        tabs = await self._browser.tabs()
        follows = not control and not self._picked
        if follows or self.tab not in {tab["id"] for tab in tabs}:
            # The one last brought forward: where the agent is, while it works; and what is
            # left when the one shown was closed.
            await self.show(tabs[0]["id"] if tabs else "")
        if self.tab:
            page = await self.page()
            seen = (await page.call("Page.getLayoutMetrics"))["cssVisualViewport"]
            self.size = (int(seen["clientWidth"]), int(seen["clientHeight"]))
        listed = [BrowserTab(id=tab["id"], title=tab["title"], url=tab["url"]) for tab in tabs]
        width, height = self.size
        return BrowserState(tabs=listed, tab=self.tab, width=width, height=height, control=control)

    async def picture(self) -> bytes | None:
        if not self.tab:
            return None
        page = await self.page()
        taking = page.call("Page.captureScreenshot", format="jpeg", quality=60)
        shot = await asyncio.wait_for(taking, PICTURE_WITHIN)
        return base64.b64decode(shot["data"])

    async def act(self, asked: BrowserInput) -> None:
        """Does on the tab shown what the viewer did on its picture."""
        if isinstance(asked, ShowTab):
            self._picked = True
            await self.show(asked.id)
            await (await self.page()).call("Page.bringToFront")
            return
        if isinstance(asked, CloseTab):
            await self._browser.shut(asked.id)
            return
        if not self.tab:
            return
        page, (width, height) = await self.page(), self.size
        match asked:
            case Pointer():
                held = asked.kind != "move"
                await page.call(
                    "Input.dispatchMouseEvent",
                    type=POINTER[asked.kind],
                    x=asked.x * width,
                    y=asked.y * height,
                    button=asked.button if held else "none",
                    clickCount=asked.clicks if held else 0,
                )
            case Wheel():
                await page.call(
                    "Input.dispatchMouseEvent",
                    type="mouseWheel",
                    x=asked.x * width,
                    y=asked.y * height,
                    deltaX=asked.dx,
                    deltaY=asked.dy,
                )
            case Key():
                fields: dict[str, Any] = {
                    "key": asked.key,
                    "code": asked.code,
                    "windowsVirtualKeyCode": asked.key_code,
                    "modifiers": asked.modifiers,
                }
                if asked.kind == "up":
                    await page.call("Input.dispatchKeyEvent", type="keyUp", **fields)
                elif asked.text:
                    await page.call(
                        "Input.dispatchKeyEvent", type="keyDown", text=asked.text, **fields
                    )
                else:
                    await page.call("Input.dispatchKeyEvent", type="rawKeyDown", **fields)
            case TypeText():
                await page.call("Input.insertText", text=asked.text)
            case Go(to="address"):
                url = asked.url.strip()
                await page.call("Page.navigate", url=url if "://" in url else f"https://{url}")
            case Go(to="reload"):
                await page.call("Page.reload")
            case Go():
                await page.call("Runtime.evaluate", expression=HISTORY[asked.to])


async def _show(socket: WebSocket, wolf: Context, viewing: Viewing) -> None:
    """Sends what the browser is and looks like, each only when it is not what was last sent."""
    said, sent = "", b""
    while True:
        try:
            state = (await viewing.state(free(wolf))).model_dump_json()
            if state != said:
                await socket.send_text(state)
                said = state
            picture = await viewing.picture()
            if picture and picture != sent:
                await socket.send_bytes(picture)
                sent = picture
        except (ApiError, TimeoutError, OSError) as error:
            # A tab closed under the viewer, or one that is not being drawn: look again.
            log.debug("the browser gave no picture: %s", error)
            await viewing.leave()
        await asyncio.sleep(EVERY)


async def _take(socket: WebSocket, wolf: Context, viewing: Viewing) -> None:
    """Takes what the viewer does. Looking at another tab is always theirs to do; a hand on
    the page only while no session is at work on the browser."""
    while True:
        message = await socket.receive()
        if message["type"] == "websocket.disconnect":
            return
        try:
            asked = BROWSER_INPUT.validate_json(message.get("text") or "")
        except ValidationError:
            continue
        if isinstance(asked, ShowTab) or free(wolf):
            with contextlib.suppress(ApiError, TimeoutError, OSError):
                await viewing.act(asked)


@router.websocket("/browser")
async def view(socket: WebSocket, wolf: Wolf) -> None:
    await socket.accept()
    browser = wolf.browser
    if browser is None:
        await socket.close(NO_BROWSER, "no_browser")
        return
    viewing = Viewing(browser)
    # While somebody watches, it stays open. Watching also opens it.
    with browser.held():
        try:
            await browser.open()
        except ApiError as error:
            await socket.close(NO_BROWSER, error.problem.code)
            return
        showing = asyncio.create_task(_show(socket, wolf, viewing))
        try:
            await _take(socket, wolf, viewing)
        finally:
            showing.cancel()
            await viewing.leave()
