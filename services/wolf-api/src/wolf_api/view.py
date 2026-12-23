"""The browser of this machine in a chat: its picture going out, a hand on it coming in."""

import asyncio
import contextlib
import logging
import re
import time
from typing import Any
from urllib.parse import quote_plus

from fastapi import APIRouter, Depends, WebSocket
from pydantic import ValidationError
from starlette.websockets import WebSocketDisconnect

from wolf_api import under
from wolf_api.browser import ManagedBrowser
from wolf_api.cdp import Cdp
from wolf_api.context import Context, Wolf, require_login
from wolf_api.errors import ApiError
from wolf_api.picture import Pictures
from wolf_contracts.api import (
    BROWSER_INPUT,
    Answer,
    BrowserClipboard,
    BrowserCursor,
    BrowserDialog,
    BrowserInput,
    BrowserList,
    BrowserState,
    BrowserStatus,
    BrowserTab,
    CloseTab,
    Go,
    Key,
    Look,
    OpenTab,
    Pick,
    Pointer,
    Room,
    Seen,
    ShowTab,
    SignIn,
    TypeText,
    Wheel,
)

router = APIRouter(dependencies=[Depends(require_login)])
log = logging.getLogger(__name__)
NO_BROWSER, UNWATCHED = 4404, 4408
# From one picture to the next at least: as many as an eye needs while the hand of the viewer is
# on the page, and enough to follow one that moves by itself or by the agent.
DRIVING, WATCHING = 1 / 30, 1 / 10
# How long after the last thing the viewer did their hand is still taken to be on the page.
HAND_STAYS = 2.0
# How long a page stands still before it is asked for a picture the browser may have skipped.
SETTLES = 0.1
# How often a page behind another tab is looked at, which the browser does not draw.
BEHIND = 0.5
# Which tab was last brought forward is asked this often: the browser does not tell.
STATE_EVERY = 1.0
# How long a viewer may take to say a picture was drawn, before the next one goes anyway.
SEEN_WITHIN = 1.0
# A viewer who has not looked for this long lets go of the browser, which may then close.
LOOKS_AGAIN_WITHIN = 600.0
# The smallest page a small room gets: below it no site is made to be read.
LEAST = 320
# How often the shape of the pointer is asked for while it moves.
POINTS = 0.1
# What is typed in the address bar: an address that says how to get there; the name of a host,
# with its port and what comes after; and anything else, words to search for.
WHOLE = re.compile(r"[a-z][a-z0-9+.-]*://|about:|data:|view-source:", re.IGNORECASE)
HOST = re.compile(r"(\[[0-9a-f:]+\]|[\w-]+(?:\.[\w-]+)*)(:\d+)?([/?#].*)?", re.IGNORECASE)
SITE = re.compile(r".+\.(?!local$|localhost$)[^\W\d][\w-]+", re.IGNORECASE)
SEARCH = "https://duckduckgo.com/?q="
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
    """Where what was typed in the address bar goes. A machine nearby, which has no name in the
    web, is asked for without encryption: it seldom has it."""
    url = typed.strip()
    if WHOLE.match(url):
        return url
    if host := HOST.fullmatch(url):
        name, port, rest = host.groups()
        if SITE.fullmatch(name):
            return f"https://{url}"
        if port or rest or name == "localhost" or name[0] == "[" or "." in name:
            return f"http://{url}"
    return SEARCH + quote_plus(url)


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
        self._page: Cdp | None = None
        self._pictures: Pictures | None = None
        # The hand of the viewer and what shows them the page reach for it at the same time.
        self._attaching = asyncio.Lock()
        # Whether the viewer chose the tab themselves: then it is not changed under them.
        self._picked = False
        # The tabs there were when last asked.
        self._known: set[str] = set()
        self.room: Room | None = None
        # The size the page was given to fit the room, if any, and the biggest its pictures are,
        # once they were started so.
        self._sizes: tuple[tuple[int, int] | None, tuple[int, int] | None] | None = None
        # Set when the viewer does something on the page, and when that was last.
        self.hand = asyncio.Event()
        self._touched = -HAND_STAYS
        # Set when there is something to show or to say, and `stale` when that is about the
        # tabs of the browser.
        self.stirred = asyncio.Event()
        self.stale = True
        # Whether the picture last sent was drawn, for a viewer that says so.
        self.drawn = asyncio.Event()
        self.says = False
        self.looking = asyncio.Event()
        self.looking.set()
        # Set when the pointer moved over the page, and where to.
        self.moved = asyncio.Event()
        self._at = (0.0, 0.0)
        # The tabs they closed: one that asks before it goes is shown to them.
        self._closing: set[str] = set()
        # The list of the page the viewer was last shown.
        self._list = ""

    async def page(self) -> tuple[Cdp, Pictures]:
        """The connection to the tab shown, and its pictures."""
        async with self._attaching:
            if self._page is None or self._pictures is None:
                page = await self._browser.attach(self.tab)
                pictures = Pictures(page, self.stirred.set)
                try:
                    await pictures.ask("Page.enable")
                except BaseException:
                    await page.close()
                    raise
                self._page, self._pictures = page, pictures
            return self._page, self._pictures

    def _most(self) -> tuple[int, int] | None:
        if (room := self.room) is None:
            return None
        return round(room.width * room.density), round(room.height * room.density)

    async def show(self, tab: str) -> None:
        """Turns to another tab. The connection to the one before is let go."""
        if tab != self.tab:
            await self.leave()
            # Said before its picture comes.
            self.tab, self.stale = tab, True

    async def leave(self) -> None:
        async with self._attaching:
            page, self._page, self._pictures, self._sizes = self._page, None, None, None
            if page is not None:
                with contextlib.suppress(Exception):
                    await page.close()

    async def state(self, control: bool) -> BrowserState:
        tabs = await self._browser.tabs()
        there = {tab["id"] for tab in tabs}
        follows = not control and not self._picked
        # What they pressed opened it and brought it forward, as a window to sign in does.
        opened = self.driven() and bool(tabs) and tabs[0]["id"] in there - self._known
        self._known = there
        if follows or opened or self.tab not in there:
            # The one last brought forward: where the agent is, while it works; and what is
            # left when the one shown was closed.
            await self.show(tabs[0]["id"] if tabs else "")
        for asks in self._closing & self._browser.pages.asking.keys():
            self._closing.remove(asks)
            self._picked = True
            await self.show(asks)
        self.stale = False
        pages = self._browser.pages
        # Listed as they were opened: going from one to another moves none.
        places = {tab: place for place, tab in enumerate(pages.tabs)}
        tabs.sort(key=lambda tab: places.get(tab["id"], len(places)))
        listed = [
            BrowserTab(
                id=tab["id"],
                title=tab["title"],
                url=tab["url"],
                loading=tab["id"] in pages.loading,
            )
            for tab in tabs
        ]
        return BrowserState(tabs=listed, tab=self.tab, control=control, dialog=self.dialog)

    @property
    def dialog(self) -> BrowserDialog | None:
        """What the page shown asks. Until it is answered it does nothing else."""
        return self._browser.pages.asking.get(self.tab)

    def told(self) -> None:
        """The pages of the browser said something."""
        self.stale = True
        self.stirred.set()

    async def fit(self, control: bool) -> None:
        """Gives the page the size of the room of a viewer who may drive it and wants it so,
        and its own back otherwise. It has its own back too when the connection ends. Then its
        pictures start: from a page that changes size after that, none may come."""
        room, wanted = self.room, None
        if control and room and room.fit:
            wanted = max(room.width, LEAST), max(room.height, LEAST)
        sizes = wanted, self._most()
        if not self.tab or sizes == self._sizes:
            return
        _, pictures = await self.page()
        if wanted:
            width, height = wanted
            size = {"width": width, "height": height, "deviceScaleFactor": 0, "mobile": False}
            await pictures.ask("Emulation.setDeviceMetricsOverride", **size)
        elif self._sizes and self._sizes[0]:
            await pictures.ask("Emulation.clearDeviceMetricsOverride")
        pictures.most = sizes[1]
        await pictures.start()
        self._sizes = sizes

    async def pictures(self) -> Pictures | None:
        return (await self.page())[1] if self.tab else None

    async def pause(self) -> None:
        """Nobody looks: the browser is left alone, on the tab and at the size it has."""
        if self._pictures is not None:
            await self._pictures.stop()

    async def again(self) -> None:
        """Starts the pictures again, from the page as it is now."""
        if self._pictures is not None:
            await self._pictures.start()

    async def cursor(self) -> BrowserCursor | None:
        """The shape the page gives the pointer where the viewer left it."""
        if not self.tab or self.dialog:
            return None
        return BrowserCursor(shape=await under.cursor((await self.page())[0], *self._at))

    def driven(self) -> bool:
        """Whether the hand of the viewer is on the page."""
        return time.monotonic() - self._touched < HAND_STAYS

    async def act(self, asked: BrowserInput) -> BrowserClipboard | BrowserList | None:
        """Does on the tab shown what the viewer did on its picture, and returns what they are
        to be told of it."""
        try:
            return await self._do(asked)
        finally:
            # Done, or not: either way the browser may have other tabs now.
            if isinstance(asked, ShowTab | OpenTab | CloseTab | Go | SignIn):
                self.told()

    async def _do(self, asked: BrowserInput) -> BrowserClipboard | BrowserList | None:
        if isinstance(asked, Room):
            self.room = asked
            self.stirred.set()
            return None
        if isinstance(asked, ShowTab):
            self._picked = True
            await self.show(asked.id)
            await self._browser.bring(asked.id)
            return None
        if isinstance(asked, OpenTab):
            self._picked = True
            await self.show(await self._browser.visit("about:blank"))
            return None
        if isinstance(asked, CloseTab):
            self._closing.add(asked.id)
            await self._browser.shut(asked.id)
            return None
        if isinstance(asked, SignIn):
            self._picked = True
            await self.show(await self._browser.sign_in())
            return None
        if isinstance(asked, Answer):
            await self._browser.pages.answer(self.tab, asked.accept, asked.text)
            return None
        if self.dialog:
            return None
        self._touched = time.monotonic()
        self.hand.set()
        if not self.tab:
            # With no page open, going somewhere opens one.
            if isinstance(asked, Go) and asked.to == "address":
                await self.show(await self._browser.visit(address(asked.url)))
            return None
        page, pictures = await self.page()
        if pictures.behind:
            # A hand on a page brings it forward: behind another it is not drawn as it changes.
            await self._browser.bring(self.tab)
        width, height = pictures.size
        if not width and isinstance(asked, Pointer | Wheel):
            # Where on the page it is, only a picture of it says.
            return None
        match asked:
            case Pointer():
                if asked.kind == "down" and asked.button == "left":
                    with contextlib.suppress(TimeoutError):
                        if found := await under.find(page, asked.x, asked.y):
                            self._list, offered = found
                            return offered
                await page.post(
                    "Input.dispatchMouseEvent",
                    type=POINTER[asked.kind],
                    x=asked.x * width,
                    y=asked.y * height,
                    button=asked.button,
                    clickCount=asked.clicks,
                    modifiers=asked.modifiers,
                )
                if asked.kind == "move" and asked.button == "none":
                    self._at = asked.x, asked.y
                    self.moved.set()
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
                    return None
                copied = ""
                if {"copy", "cut"} & set(asked.commands):
                    said = await pictures.ask("Runtime.evaluate", expression=SELECTED)
                    copied = said["result"].get("value", "")
                if asked.commands:
                    fields["commands"] = asked.commands
                if asked.text:
                    await page.post(
                        "Input.dispatchKeyEvent", type="keyDown", text=asked.text, **fields
                    )
                else:
                    await page.post("Input.dispatchKeyEvent", type="rawKeyDown", **fields)
                return BrowserClipboard(text=copied) if copied else None
            case Pick():
                await under.pick(page, self._list, asked.option)
            case TypeText():
                await page.post("Input.insertText", text=asked.text)
            case Go(to="address"):
                await page.post("Page.navigate", url=address(asked.url))
            case Go(to="reload"):
                await page.post("Page.reload")
            case Go(to="stop"):
                await page.post("Page.stopLoading")
            case Go():
                await page.post("Runtime.evaluate", expression=HISTORY[asked.to])
        return None


async def _within(event: asyncio.Event, seconds: float) -> bool:
    """Whether it came to be set in that long."""
    with contextlib.suppress(TimeoutError):
        await asyncio.wait_for(event.wait(), max(seconds, 0))
    return event.is_set()


async def _send(socket: WebSocket, viewing: Viewing, pictures: Pictures) -> None:
    """Sends the last picture, if there is one, and lets the browser draw the next one once
    this one was drawn and its time went by. One at a time: on a slow link what is seen is the
    page as it is, not a queue of how it was."""
    began, driven, held = time.monotonic(), viewing.driven(), False
    if picture := await pictures.take():
        held = not driven and await pictures.hold()
        viewing.drawn.clear()
        await socket.send_bytes(picture)
        if viewing.says:
            await _within(viewing.drawn, SEEN_WITHIN)
        took = time.monotonic() - began
        if driven:
            await asyncio.sleep(DRIVING - took)
        else:
            # A hand put on the page is answered at once.
            viewing.hand.clear()
            await _within(viewing.hand, WATCHING - took)
    if held:
        await pictures.start()
    else:
        await pictures.more()


async def _show(socket: WebSocket, wolf: Context, viewing: Viewing) -> None:
    """Sends what the browser is and looks like, each only when it is not what was last sent."""
    said, looked, control = "", 0.0, None
    while True:
        rest, pictures = STATE_EVERY, None
        viewing.stirred.clear()
        try:
            if not viewing.looking.is_set():
                await viewing.pause()
                if not await _within(viewing.looking, LOOKS_AGAIN_WITHIN):
                    await socket.close(UNWATCHED, "unwatched")
                    return
                await viewing.again()
            # Whose turn it is costs nothing to know, and is said the moment it changes.
            turn = free(wolf)
            if viewing.stale or turn != control or time.monotonic() - looked >= STATE_EVERY:
                looked, control = time.monotonic(), turn
                state = (await viewing.state(turn)).model_dump_json()
                if state != said:
                    await socket.send_text(state)
                    said = state
            if viewing.dialog:
                # Said to the viewer already. There is no picture until it is answered.
                await _within(viewing.stirred, rest)
                continue
            await viewing.fit(turn)
            pictures = await viewing.pictures()
            if viewing.stale:
                # Turned to another tab meanwhile, which is said before its picture is sent.
                continue
            if pictures:
                await _send(socket, viewing, pictures)
                rest = SETTLES if pictures.skipped else BEHIND if pictures.behind else rest
            quiet = not await _within(viewing.stirred, rest)
            if quiet and pictures and (pictures.skipped or pictures.silent):
                await viewing.again()
        except (ApiError, TimeoutError, OSError) as error:
            # A tab closed under the viewer, or one that does not answer: look again.
            log.debug("the browser gave no picture: %s", error)
            await viewing.leave()
            await _within(viewing.stirred, BEHIND)


async def _point(socket: WebSocket, viewing: Viewing) -> None:
    """Tells the viewer the shape of the pointer as it goes over the page, when it changes."""
    told = None
    while True:
        await viewing.moved.wait()
        viewing.moved.clear()
        with contextlib.suppress(ApiError, TimeoutError, OSError, WebSocketDisconnect):
            shape = await viewing.cursor()
            if shape and shape != told:
                await socket.send_text(shape.model_dump_json())
                told = shape
        await asyncio.sleep(POINTS)


async def _follow(wolf: Context, viewing: Viewing) -> None:
    """Has whose turn it is looked at again as soon as a session starts or ends one."""
    with wolf.changes.listen() as changes:
        while True:
            if await changes.get() == "sessions":
                viewing.stirred.set()


def _always(asked: BrowserInput) -> bool:
    """What is the viewer's to do whoever has the browser: how they look at it, letting go of
    what they pressed while it was theirs, and answering a page, which holds an agent too."""
    lets_go = isinstance(asked, Pointer | Key) and asked.kind == "up"
    return lets_go or isinstance(asked, ShowTab | Room | Answer)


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
        elif isinstance(asked, Look):
            if asked.on:
                viewing.looking.set()
            else:
                viewing.looking.clear()
            viewing.stirred.set()
        elif _always(asked) or free(wolf):
            with contextlib.suppress(ApiError, TimeoutError, OSError, WebSocketDisconnect):
                if said := await viewing.act(asked):
                    await socket.send_text(said.model_dump_json())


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
    with browser.held(viewing.told):
        try:
            # A person who signs in and comes back finds it as they left it.
            await browser.open(keep=True)
        except ApiError as error:
            await socket.close(NO_BROWSER, error.problem.code)
            return
        showing = asyncio.create_task(_show(socket, wolf, viewing))
        taking = asyncio.create_task(_take(socket, wolf, viewing))
        following = asyncio.create_task(_follow(wolf, viewing))
        pointing = asyncio.create_task(_point(socket, viewing))
        try:
            await asyncio.wait({showing, taking}, return_when=asyncio.FIRST_COMPLETED)
            broken = showing.exception() if showing.done() and not showing.cancelled() else None
            # A viewer who left in the middle of a picture broke nothing.
            if broken and not isinstance(broken, WebSocketDisconnect):
                # Never a view that stands still: it is ended, and the viewer asks for another.
                log.error("the view of the browser broke", exc_info=broken)
                await socket.close(1011, "view_failed")
        finally:
            for task in (showing, taking, following, pointing):
                task.cancel()
            await viewing.leave()
