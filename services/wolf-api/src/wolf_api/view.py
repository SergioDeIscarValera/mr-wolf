"""The browser of this machine in a chat: its picture going out, a hand on it coming in."""

import asyncio
import base64
import contextlib
import logging
import time
from typing import Any

from fastapi import APIRouter, Depends, WebSocket
from pydantic import ValidationError
from starlette.websockets import WebSocketDisconnect

from wolf_api.browser import Cdp, ManagedBrowser
from wolf_api.context import Context, Wolf, require_login
from wolf_api.errors import ApiError
from wolf_contracts.api import (
    BROWSER_INPUT,
    BrowserClipboard,
    BrowserInput,
    BrowserState,
    BrowserStatus,
    BrowserTab,
    CloseTab,
    Go,
    Key,
    Pointer,
    Scale,
    Seen,
    ShowTab,
    SignIn,
    TypeText,
    Wheel,
)

router = APIRouter(dependencies=[Depends(require_login)])
log = logging.getLogger(__name__)
NO_BROWSER = 4404
# From one picture to the next: this long while the page moves or the viewer does something,
# which is as many as an eye needs; twice as long each time nothing moved, up to the last.
SOON, LATE = 0.04, 0.5
# While only the agent moves it there is no hand to answer to: this is often enough.
WATCHING = 0.15
# What the browser is, its tabs and its size, is asked this often: it changes far less.
STATE_EVERY = 1.0
# How long a picture may take: a tab that is not being drawn never answers.
PICTURE_WITHIN = 2
# How long a viewer may take to say a picture was drawn, before the next one goes anyway.
SEEN_WITHIN = 1.0
POINTER = {"move": "mouseMoved", "down": "mousePressed", "up": "mouseReleased"}
HISTORY = {"back": "history.back()", "forward": "history.forward()"}
# What is selected on the page, in a field or out of one. Never what a password field holds.
SELECTED = """(() => {
  const field = document.activeElement
  if (field && typeof field.value === 'string' && typeof field.selectionStart === 'number') {
    const { type, value, selectionStart, selectionEnd } = field
    return type === 'password' ? '' : value.slice(selectionStart, selectionEnd)
  }
  return String(getSelection() ?? '')
})()"""


def address(typed: str) -> str:
    """Where what was typed in the address bar goes: the web, unless it names its scheme."""
    url = typed.strip()
    return url if "://" in url else f"https://{url}"


def free(wolf: Context) -> bool:
    """Whether a person may drive the browser: not while a session is at work on it. One that
    stopped to ask something is not at work."""
    own = wolf.settings.default_browser
    return not any(
        session.state == "busy" and not session.info.waiting and session.info.browser == own
        for session in wolf.registry.all()
    )


def shape(jpeg: bytes) -> tuple[int, int]:
    """How wide and how high a JPEG is, as its header says. Not one: nothing by nothing."""
    at = 2
    while at + 9 <= len(jpeg) and jpeg[at] == 0xFF:
        kind, length = jpeg[at + 1], int.from_bytes(jpeg[at + 2 : at + 4])
        # The frame header, in any of the ways a JPEG is coded.
        if 0xC0 <= kind <= 0xCF and kind not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(jpeg[at + 7 : at + 9]), int.from_bytes(jpeg[at + 5 : at + 7])
        at += 2 + length
    return 0, 0


class Viewing:
    """One viewer of the browser: the tab they look at and the connection to it."""

    def __init__(self, browser: ManagedBrowser) -> None:
        self._browser = browser
        self.tab = ""
        self._page: Cdp | None = None
        # Whether the viewer chose the tab themselves: then it is not changed under them.
        self._picked = False
        # How big its picture comes, against the page.
        self.scale = 1.0
        # The part of the page the last picture shows, in the pixels of the page: where a
        # press on the picture lands. The window, and how many dots of the screen one of
        # its pixels takes.
        self.size = self._window = (0.0, 0.0)
        self._dense = 1.0
        self._last = ""
        # Set when the viewer did something: the picture is worth another look at once, and
        # what the browser is too when it was about its tabs.
        self.stirred = asyncio.Event()
        self.stale = True
        # Whether the picture last sent was drawn, for a viewer that says so.
        self.drawn = asyncio.Event()
        self.says = False
        # What the viewer copied or cut last, until they are sent it.
        self.copied = ""

    async def page(self) -> Cdp:
        if self._page is None:
            self._page = await self._browser.attach(self.tab)
        return self._page

    async def show(self, tab: str) -> None:
        """Turns to another tab. The connection to the one before is let go."""
        if tab != self.tab:
            await self.leave()
            self.tab, self._last = tab, ""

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
            metrics = await page.call("Page.getLayoutMetrics")
            seen = metrics["cssVisualViewport"]
            self._window = (seen["clientWidth"], seen["clientHeight"])
            dots = metrics.get("visualViewport", seen)["clientWidth"]
            self._dense = dots / seen["clientWidth"] if seen["clientWidth"] else 1.0
            if not self._last:
                # No picture of it yet: the page is the best guess of what one will show.
                self.size = self._window
        self.stale = False
        listed = [BrowserTab(id=tab["id"], title=tab["title"], url=tab["url"]) for tab in tabs]
        width, height = (int(side) for side in self._window)
        return BrowserState(tabs=listed, tab=self.tab, width=width, height=height, control=control)

    async def picture(self) -> bytes | None:
        """The tab as it looks now, or nothing when it looks as it did the last time."""
        if not self.tab:
            return None
        # The viewer may ask for another size while this picture is taken: it is taken, whole,
        # at the size asked for when it began.
        page, scale, window = await self.page(), self.scale, self._window
        how: dict[str, Any] = {"format": "jpeg", "quality": 60, "optimizeForSpeed": True}
        if scale < 1:
            # A smaller picture is cut from the page, so from where the page is scrolled to.
            seen = (await page.call("Page.getLayoutMetrics"))["cssVisualViewport"]
            window = (seen["clientWidth"], seen["clientHeight"])
            how["clip"] = {
                "x": seen["pageX"],
                "y": seen["pageY"],
                "width": window[0],
                "height": window[1],
                "scale": scale,
            }
        taking = page.call("Page.captureScreenshot", **how)
        shot = (await asyncio.wait_for(taking, PICTURE_WITHIN))["data"]
        if shot == self._last:
            return None
        self._last, picture = shot, base64.b64decode(shot)
        if scale < 1:
            self.size = window
        else:
            # The whole window, its scroll bars too: wider than the page by what they take.
            wide, high = shape(picture)
            self.size = (wide / self._dense, high / self._dense) if wide else self._window
        return picture

    async def act(self, asked: BrowserInput) -> None:
        """Does on the tab shown what the viewer did on its picture."""
        try:
            await self._do(asked)
        finally:
            # Done, or not: either way what the browser shows may be something else now.
            self.stale = self.stale or isinstance(asked, ShowTab | CloseTab | Go | SignIn)
            self.stirred.set()

    async def _do(self, asked: BrowserInput) -> None:
        if isinstance(asked, Scale):
            self.scale = asked.scale
            return
        if isinstance(asked, ShowTab):
            self._picked = True
            await self.show(asked.id)
            await (await self.page()).call("Page.bringToFront")
            return
        if isinstance(asked, CloseTab):
            await self._browser.shut(asked.id)
            return
        if isinstance(asked, SignIn):
            self._picked = True
            await self.show(await self._browser.sign_in())
            return
        if not self.tab:
            # With no page open, going somewhere opens one.
            if isinstance(asked, Go) and asked.to == "address":
                await self.show(await self._browser.visit(address(asked.url)))
            return
        page, (width, height) = await self.page(), self.size
        match asked:
            case Pointer():
                await page.post(
                    "Input.dispatchMouseEvent",
                    type=POINTER[asked.kind],
                    x=asked.x * width,
                    y=asked.y * height,
                    button=asked.button,
                    clickCount=asked.clicks,
                    modifiers=asked.modifiers,
                )
            case Wheel():
                await page.post(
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
                    await page.post("Input.dispatchKeyEvent", type="keyUp", **fields)
                    return
                if {"copy", "cut"} & set(asked.commands):
                    found = await page.call("Runtime.evaluate", expression=SELECTED)
                    self.copied = found["result"].get("value") or self.copied
                if asked.commands:
                    fields["commands"] = asked.commands
                if asked.text:
                    await page.post(
                        "Input.dispatchKeyEvent", type="keyDown", text=asked.text, **fields
                    )
                else:
                    await page.post("Input.dispatchKeyEvent", type="rawKeyDown", **fields)
            case TypeText():
                await page.post("Input.insertText", text=asked.text)
            case Go(to="address"):
                await page.post("Page.navigate", url=address(asked.url))
            case Go(to="reload"):
                await page.post("Page.reload")
            case Go():
                await page.post("Runtime.evaluate", expression=HISTORY[asked.to])


async def _show(socket: WebSocket, wolf: Context, viewing: Viewing) -> None:
    """Sends what the browser is and looks like, each only when it is not what was last sent."""
    said = ""
    looked, control, rest = 0.0, None, SOON
    while True:
        began, changed = time.monotonic(), viewing.stirred.is_set()
        viewing.stirred.clear()
        try:
            if viewing.copied:
                copied, viewing.copied = viewing.copied, ""
                await socket.send_text(BrowserClipboard(text=copied).model_dump_json())
            # Whose turn it is costs nothing to know, and is said the moment it changes.
            turn = free(wolf)
            if viewing.stale or turn != control or time.monotonic() - looked >= STATE_EVERY:
                looked, control = time.monotonic(), turn
                state = (await viewing.state(turn)).model_dump_json()
                if state != said:
                    await socket.send_text(state)
                    said = state
            if picture := await viewing.picture():
                viewing.drawn.clear()
                await socket.send_bytes(picture)
                changed = True
                # One at a time: on a slow link the next is taken when this one has arrived,
                # so what is seen is the page as it is, not a queue of how it was.
                if viewing.says:
                    with contextlib.suppress(TimeoutError):
                        await asyncio.wait_for(viewing.drawn.wait(), SEEN_WITHIN)
        except (ApiError, TimeoutError, OSError) as error:
            # A tab closed under the viewer, or one that is not being drawn: look again.
            log.debug("the browser gave no picture: %s", error)
            await viewing.leave()
        rest = SOON if changed else min(rest * 2, LATE)
        # What the picture took counts as rest. Something the viewer does ends it: its answer
        # is what they are waiting for.
        left = (rest if control else max(rest, WATCHING)) - (time.monotonic() - began)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(viewing.stirred.wait(), max(left, 0))


def _always(asked: BrowserInput) -> bool:
    """What is the viewer's to do whoever has the browser: how they look at it, and letting go
    of what they pressed while it was theirs."""
    lets_go = isinstance(asked, Pointer | Key) and asked.kind == "up"
    return lets_go or isinstance(asked, ShowTab | Scale)


async def _take(socket: WebSocket, wolf: Context, viewing: Viewing) -> None:
    """Takes what the viewer does. A hand on the page only while no session is at work on the
    browser."""
    while True:
        message = await socket.receive()
        if message["type"] == "websocket.disconnect":
            return
        try:
            asked = BROWSER_INPUT.validate_json(message.get("text") or "")
        except ValidationError:
            continue
        if isinstance(asked, Seen):
            viewing.says = True
            viewing.drawn.set()
        elif _always(asked) or free(wolf):
            with contextlib.suppress(ApiError, TimeoutError, OSError):
                await viewing.act(asked)


@router.get("/browser/status")
async def status(wolf: Wolf) -> BrowserStatus:
    if wolf.browser is None:
        return BrowserStatus()
    return BrowserStatus(signed_in=wolf.browser.signed_in, signing_in=wolf.browser.signing_in)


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
            # A person who signs in and comes back finds it as they left it.
            await browser.open(keep=True)
        except ApiError as error:
            await socket.close(NO_BROWSER, error.problem.code)
            return
        showing = asyncio.create_task(_show(socket, wolf, viewing))
        taking = asyncio.create_task(_take(socket, wolf, viewing))
        try:
            await asyncio.wait({showing, taking}, return_when=asyncio.FIRST_COMPLETED)
            broken = showing.exception() if showing.done() and not showing.cancelled() else None
            # A viewer who left in the middle of a picture broke nothing.
            if broken and not isinstance(broken, WebSocketDisconnect):
                # Never a view that stands still: it is ended, and the viewer asks for another.
                log.error("the view of the browser broke", exc_info=broken)
                await socket.close(1011, "view_failed")
        finally:
            showing.cancel()
            taking.cancel()
            await viewing.leave()
