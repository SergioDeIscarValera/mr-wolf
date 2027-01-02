"""The web in a real browser, on the real service: what a person sees and does.

Not part of the gate: it needs a browser on this machine, named by `WOLF_BROWSER_COMMAND`,
and the built web. The engine is a scripted one, so it spends nothing.
"""

import asyncio
import base64
import hashlib
import itertools
import json
import os
import shlex
import shutil
import socket
import statistics
import struct
import subprocess
import tempfile
import time
import zlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn

from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api.app import create_app
from wolf_api.auth import hash_password
from wolf_api.browser import ManagedBrowser
from wolf_api.calls.exchange import Exchange
from wolf_api.cdp import Cdp
from wolf_api.machine.reader import Machine
from wolf_api.push.devices import Devices
from wolf_api.push.fake import Phone
from wolf_api.push.herald import Herald
from wolf_api.settings import Settings
from wolf_api.site import Site
from wolf_api.terminal import Terminals
from wolf_contracts import engine as wire
from wolf_contracts.api import SessionLoad
from wolf_voice.fake import COMMAND as HEARS
from wolf_voice.fake import LINE, NOTICES, SPEAKS
from wolf_voice.listener import Listener
from wolf_voice.speaker import Speaker
from wolf_voice.transcriber import Transcriber

COMMAND = shlex.split(os.environ.get("WOLF_BROWSER_COMMAND", ""))
DIST = Path(__file__).parents[3] / "apps" / "wolf-web" / "dist"
pytestmark = [
    pytest.mark.screen,
    pytest.mark.skipif(not COMMAND, reason="WOLF_BROWSER_COMMAND names no browser to run"),
    pytest.mark.skipif(not (DIST / "index.html").exists(), reason="the web is not built"),
]

# With no window: it runs the same on a server, and opens nothing on a desk.
# In English, whatever the machine speaks: the scenarios find things by what they say.
# Silent: whoever runs the tests may be listening to something else.
HEADLESS = (
    "--headless=new",
    "--mute-audio",
    "--window-size=1400,900",
    "--lang=en-US",
    "--accept-lang=en-US",
)
# A microphone that beeps, given to whoever asks: nobody is there to allow it.
MICROPHONE = ("--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream")
LIMITS = {"five_hour": 0.8, "seven_day": 0.8}
USAGE = wire.UsageReported(
    windows={"five_hour": wire.Window(used=0.3), "seven_day": wire.Window(used=0.46)}
)
# The shell of the terminal: no profile, and a prompt of its own, the same on every machine.
SHELL = ("bash", "--norc", "--noprofile", "-i")
SHELL_ENV = {
    "PATH": os.environ["PATH"],
    "PS1": "car$ ",
    "HOME": str(Path.home()),
    "LANG": "C.UTF-8",
}
TERMINAL = "section[aria-label='The terminal of the server']"
# What the terminal shows, row after row, as text.
ROWS = f"(document.querySelector(`{TERMINAL} .xterm-rows`)?.innerText ?? '')"
# What every look at the page starts with: a thing of that kind with that name, as a person
# would find it; the middle of a thing, to press it; and how far a box is from its end.
HELPERS = """
const by = (what, name) => [...document.querySelectorAll(what)].find((one) =>
  one.hasAttribute('aria-label') ? one.getAttribute('aria-label').startsWith(name)
    : (one.textContent || '').includes(name));
const middle = (one) => one && (({ x, y, width, height }) =>
  [x + width / 2, y + height / 2])(one.getBoundingClientRect());
const asked = (name) => by('label', name)?.control;
const gap = (one) => one.scrollHeight - one.scrollTop - one.clientHeight;
"""
VIEW = "section[aria-label='The browser of the server']"
PICTURE = f"document.querySelector(`{VIEW} canvas`)"
# The page the server browser shows: a mark to press near its right edge, more below than
# fits, and something that moves. A press on the mark turns the page green.
REMOTE = """
document.documentElement.innerHTML = `<body style="margin:0;background:white;font:32px sans-serif">
  <div id=moves style="position:fixed;left:40px;top:40px"></div>
  <div id=mark style="position:fixed;right:60px;top:300px;width:18px;height:18px;
    background:#f0f"></div>
  <div style="height:3000px;width:10px"></div></body>`;
window.pressed = [];
addEventListener('click', (event) => {
  const mark = document.getElementById('mark').getBoundingClientRect();
  const inside = event.clientX >= mark.left && event.clientX <= mark.right
    && event.clientY >= mark.top && event.clientY <= mark.bottom;
  window.pressed.push(inside);
  if (inside) document.body.style.background = '#0c0';
});
let count = 0;
setInterval(() => { document.getElementById('moves').textContent = 'frame ' + count++ }, 16);
'ready'
"""
# In the viewer: every frame it draws, what the picture shows at its middle and where the mark is.
PROBE = """(() => {
  const small = document.createElement('canvas');
  small.width = 160; small.height = 100;
  const pen = small.getContext('2d', { willReadFrequently: true });
  window.probe = { frames: 0, blank: 0, now: false, pressedAt: 0, greenAt: 0, mark: null };
  addEventListener('pointerdown', () => { probe.pressedAt = performance.now() }, true);
  const look = () => {
    const picture = PICTURE;
    if (picture && picture.width) {
      pen.clearRect(0, 0, 160, 100);
      pen.drawImage(picture, 0, 0, 160, 100);
      const dots = pen.getImageData(0, 0, 160, 100).data;
      let light = 0, seen = 0, green = 0, x = 0, y = 0, marks = 0;
      for (let at = 0; at < dots.length; at += 4) {
        const [r, g, b, a] = [dots[at], dots[at + 1], dots[at + 2], dots[at + 3]];
        seen += a; light += r + g + b;
        if (g > 150 && r < 90 && b < 90) green++;
        if (r > 180 && b > 180 && g < 90) {
          marks++; x += (at / 4) % 160; y += Math.floor(at / 4 / 160);
        }
      }
      probe.frames++;
      if (seen === 0 || light < 160 * 100 * 3 * 16) probe.blank++;
      probe.now = green > 8000;
      if (probe.now) probe.greenAt ||= performance.now();
      probe.mark = marks ? [(x / marks + 0.5) / 160, (y / marks + 0.5) / 100] : null;
    }
    requestAnimationFrame(look);
  };
  look();
  return 'probing';
})()
""".replace("PICTURE", PICTURE)


def png(width: int, height: int, seed: int) -> bytes:
    """A picture of that size that does not compress: it takes its time to arrive."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    rows = (hashlib.shake_256(f"{seed}.{row}".encode()).digest(width * 3) for row in range(height))
    dots = zlib.compress(b"".join(b"\x00" + row for row in rows), 1)
    head = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", dots) + chunk(b"IEND", b"")


class Screen:
    """A page of a real browser, looked at and pressed as a person would."""

    def __init__(self, page: Cdp) -> None:
        self.page = page

    async def js(self, expression: str) -> Any:
        got = await self.page.call(
            "Runtime.evaluate",
            expression=f"(() => {{ {HELPERS} return {expression} }})()",
            awaitPromise=True,
            returnByValue=True,
        )
        assert "exceptionDetails" not in got, got["exceptionDetails"]
        return got["result"].get("value")

    async def until(self, expression: str, seconds: float = 20) -> Any:
        for _ in range(int(seconds * 20)):
            if got := await self.js(expression):
                return got
            await asyncio.sleep(0.05)
        shown = await self.js("document.body.innerText.slice(0, 400)")
        raise AssertionError(f"never: {expression}\nThe page shows: {shown}")

    async def press_at(self, x: float, y: float) -> None:
        for kind, held in (("mouseMoved", 0), ("mousePressed", 1), ("mouseReleased", 1)):
            button = "left" if held else "none"
            await self.page.call(
                "Input.dispatchMouseEvent", type=kind, x=x, y=y, button=button, clickCount=held
            )

    async def enter(self) -> None:
        """The Enter key, down and up, on whatever has the keys."""
        for kind in ("keyDown", "keyUp"):
            text = "\r" if kind == "keyDown" else ""
            await self.page.call(
                "Input.dispatchKeyEvent",
                type=kind,
                key="Enter",
                code="Enter",
                windowsVirtualKeyCode=13,
                text=text,
            )

    async def write(self, element: str, text: str) -> None:
        """Puts the keys on what `element` finds and writes there, over whatever it held."""
        await self.press(element)
        await self.js(f"{element}.select()")
        await self.page.call("Input.insertText", text=text)

    async def press(self, element: str) -> None:
        """Presses the middle of what `element` finds, once it is there."""
        await self.press_at(*await self.until(f"middle({element})"))

    async def phone(self, width: int = 390) -> None:
        """From here on the page is on a phone: narrow, and pressed with a finger."""
        # The mouse of before is left where nothing scrolls under it.
        await self.page.call("Input.dispatchMouseEvent", type="mouseMoved", x=0, y=0)
        await self.page.call("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=5)
        await self.page.call(
            "Emulation.setDeviceMetricsOverride",
            width=width,
            height=800,
            deviceScaleFactor=1,
            mobile=True,
        )

    async def tap(self, element: str) -> None:
        """A finger on the middle of what `element` finds, and off it."""
        await self.slide(element)

    async def slide(self, element: str, across: float = 0, down: float = 0) -> None:
        """A finger on the middle of what `element` finds, taken `across` the screen or `down` it,
        and off it."""
        x, y = await self.until(f"middle({element})")
        steps = 8 if across or down else 0
        path = [
            {"x": x + across * step / steps, "y": y + down * step / steps}
            for step in range(1, steps + 1)
        ]
        for kind, points in (
            ("touchStart", [{"x": x, "y": y}]),
            *(("touchMove", [point]) for point in path),
            ("touchEnd", []),
        ):
            await self.page.call("Input.dispatchTouchEvent", type=kind, touchPoints=points)


class Offered(FakeEngine):
    """An engine with the models every level names, as the login of a machine has."""

    async def models(self) -> list[wire.ModelOption]:
        return [
            wire.ModelOption(id=model, name=model.title(), efforts=["medium", "high"])
            for model in ("haiku", "sonnet", "opus")
        ]


@dataclass
class Stage:
    screen: Screen
    remote: ManagedBrowser
    engine: FakeEngine
    http: httpx.AsyncClient
    viewer: ManagedBrowser
    browser: str = "server"

    async def session(self, *events: wire.Event) -> str:
        """A session of the server browser, with one turn that said `events`."""
        made = await self.http.post(
            "/api/sessions", json={"project": "car", "browser": self.browser}
        )
        session = str(made.json()["id"])
        await self.say(session, *events)
        return session

    async def say(self, session: str, *events: wire.Event) -> None:
        """One more turn of that session, which says `events` and ends."""
        prompt = {"type": "prompt", "text": "Fill the basket."}
        await self.http.post(f"/api/sessions/{session}/commands", json=prompt)
        for event in (*events, wire.TurnFinished(outcome="completed")):
            self.engine.session.queue.put_nowait(event)
        for _ in range(400):
            if (await self.http.get(f"/api/sessions/{session}")).json()["state"] == "idle":
                return
            await asyncio.sleep(0.05)
        raise AssertionError("the turn never ended")

    async def open(self) -> None:
        """The person opens that session from the sidebar, and it is there to read."""
        await self.screen.press("by('nav button', 'Fill the basket.')")
        await self.screen.until("!!by('section', 'Session in car')")
        await self.screen.until("!by('[role=status]', 'Loading the conversation')")

    async def go(self, path: str) -> None:
        """The person, with the browser of the server in their hand and no tab open in it,
        writes an address of this server."""
        await self.screen.until("!!by('div', 'No tab is open. Take control')")
        await self.screen.press("by('button', 'Take control')")
        await self.screen.press("by('input', 'Address')")
        await self.screen.page.call("Input.insertText", text=str(self.http.base_url.join(path)))
        await self.screen.enter()
        await self.screen.until(f"{PICTURE} && {PICTURE}.width > 0")
        # Its place is there from before the tab is.
        for _ in range(200):
            if await self.remote.tabs():
                return
            await asyncio.sleep(0.05)
        raise AssertionError("no tab was opened")


@asynccontextmanager
async def staged(
    root: Path,
    engine: FakeEngine | None = None,
    browser: str = "server",
    data: Path | None = None,
    voice: Transcriber | None = None,
    speaker: Speaker | None = None,
    herald: Herald | None = None,
    password: str | None = None,
) -> AsyncIterator[Stage]:
    (root / "projects" / "car").mkdir(parents=True)
    engine = engine or FakeEngine(*[USAGE] * 50)
    settings = Settings(
        projects_root=root / "projects",
        browsers={browser: "x"},
        web_dist=DIST,
        data_dir=data,
        password_hash=hash_password(password) if password else None,
        secret="pretty please" if password else None,
        hears=voice is not None,
        speaks=speaker is not None,
    )
    guarded = GuardedEngine(engine, UsageGuard(limits=LIMITS))
    # Not under /tmp: a browser of a snap has a /tmp of its own, which nothing here can empty,
    # and the profiles of every run would pile up in it. The home is the same for both.
    profiles = Path(tempfile.mkdtemp(prefix="wolf-screen-", dir=Path.home()))
    remote = ManagedBrowser([*COMMAND, *HEADLESS], profiles / "remote")
    viewer = ManagedBrowser([*COMMAND, *HEADLESS, *MICROPHONE], profiles / "viewer")
    terminals = Terminals(SHELL_ENV, SHELL)
    app = create_app(
        guarded,
        settings,
        browser=remote,
        terminals=terminals,
        voice=voice,
        speaker=speaker,
        herald=herald,
        exchange=Exchange(lambda: Listener(NOTICES)),
    )
    site = Site(app, DIST)
    with socket.socket() as listening:
        listening.bind(("127.0.0.1", 0))
        address = f"http://127.0.0.1:{listening.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(site, log_level="warning"))
        serving = asyncio.create_task(server.serve(sockets=[listening]))
        try:
            await viewer.open()
            page = await viewer.attach(await viewer.visit("about:blank"))
            async with httpx.AsyncClient(base_url=address) as http:
                yield Stage(Screen(page), remote, engine, http, viewer, browser)
        finally:
            await viewer.close()
            server.should_exit = True
            await serving
            shutil.rmtree(profiles, ignore_errors=True)


async def test_screen_a_long_session_opened_draws_its_end_and_nothing_on_the_way(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        said = [wire.Text(text=f"Step {n} is done.\n\n- one\n- two") for n in range(1500)]
        await stage.session(*said)
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.until("!!by('nav button', 'Fill the basket.')")
        # Every item the chat puts in its list, from the moment the session is opened.
        await screen.js(
            """(window.drawn = 0, new MutationObserver((changes) => {
              for (const change of changes)
                if (change.target.parentElement?.matches('section .overflow-y-auto'))
                  window.drawn += change.addedNodes.length
            }).observe(document.body, { childList: true, subtree: true }), true)"""
        )
        await stage.open()
        await screen.until("!!by('p', 'Step 1499 is done.')")
        await asyncio.sleep(0.5)
        # The end it shows and the button to see what came before: not every page of the
        # session on its way there.
        assert await screen.js("window.drawn") <= 160


async def test_screen_a_long_session_says_it_is_loading_and_never_that_it_is_empty(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        await stage.session(*[wire.Text(text=f"Step {n} is done.") for n in range(1500)])
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.until("!!by('nav button', 'Fill the basket.')")
        # What each frame of the page showed, from the moment the session is opened.
        await screen.js(
            """(window.seen = { empty: false, loading: false }, (function look() {
              seen.empty ||= !!by('p', 'Nothing said yet.')
              seen.loading ||= !!by('[role=status]', 'Loading the conversation')
              requestAnimationFrame(look)
            })(), true)"""
        )
        await stage.open()
        await screen.until("!!by('p', 'Step 1499 is done.')")
        assert await screen.js("seen") == {"empty": False, "loading": True}
        assert await screen.js("!by('[role=status]', 'Loading the conversation')")


async def test_screen_the_panel_of_a_long_session_opens_at_once_and_reaches_its_first_task(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        done = [
            event
            for n in range(1500)
            for event in (
                wire.TaskStarted(task_id=f"t{n}", kind="command", description=f"Wash {n} is on"),
                wire.TaskFinished(task_id=f"t{n}", outcome="completed", summary="Clean."),
            )
        ]
        await stage.session(*done)
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        await screen.press("by('button', 'Show the panel of this session')")
        await screen.until("!!by('aside button', 'Wash 1499 is on')")
        # All of them at once froze a phone for seconds.
        assert await screen.js("document.querySelectorAll('aside li').length") < 100
        down = "document.querySelector('aside').scrollTop = 1e9"
        await screen.until(f"({down}, !!by('aside button', 'Wash 0 is on'))")


async def test_screen_the_output_of_a_tool_arrives_whole_only_once_it_is_opened(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        output = "a line of output\n" * 2000 + "THE LAST LINE"
        await stage.session(
            wire.ToolCall(call_id="1", tool="Bash", input={"command": "cat plan.md"}),
            wire.ToolResult(call_id="1", output=output),
        )
        screen = stage.screen
        await screen.page.call("Page.enable")
        # Every byte the streams of the page bring, from before it opens the session.
        await screen.page.call(
            "Page.addScriptToEvaluateOnNewDocument",
            source="""window.brought = 0
              window.WebSocket = class extends WebSocket {
                constructor(...given) {
                  super(...given)
                  this.addEventListener('message', ({ data }) => {
                    window.brought += data.length ?? 0
                  })
                }
              }""",
        )
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.until("!!by('nav button', 'Fill the basket.')")
        await stage.open()
        await screen.until("!!by('summary', 'Bash')")
        assert 0 < await screen.js("window.brought") < 5000
        await screen.press("by('summary', 'Bash')")
        await screen.until("!!by('details pre', 'THE LAST LINE')")
        assert not await screen.js("!!by('[role=status]', 'Reading the rest')")


async def test_screen_a_session_opening_on_a_slow_link_never_says_it_reconnects(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        await stage.session(wire.Text(text="The basket is ready."))
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.until("!!by('nav button', 'Fill the basket.')")
        await screen.page.call("Network.enable")
        await screen.page.call(
            "Network.emulateNetworkConditions",
            offline=False,
            latency=600,
            downloadThroughput=250_000,
            uploadThroughput=250_000,
        )
        await screen.js(
            """(window.seen = { reconnecting: false }, (function look() {
              seen.reconnecting ||= document.body.innerText.includes('Reconnecting')
              requestAnimationFrame(look)
            })(), true)"""
        )
        await stage.open()
        await screen.until("!!by('p', 'The basket is ready.')")
        assert await screen.js("seen") == {"reconnecting": False}


async def test_screen_a_conversation_read_before_shows_at_once_with_what_came_since(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        other = await stage.session()
        long = await stage.session(*[wire.Text(text=f"Step {n} is done.") for n in range(1500)])
        await stage.http.patch(f"/api/sessions/{other}", json={"title": "The Bonnie situation"})
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        await screen.until("!!by('p', 'Step 1499 is done.')")
        await screen.press("by('nav button', 'The Bonnie situation')")
        await screen.until("!!by('h2', 'The Bonnie situation')")
        await stage.say(long, wire.Text(text="And the tyres."))

        await screen.js(
            """(window.seen = { loading: false }, (function look() {
              seen.loading ||= !!by('[role=status]', 'Loading the conversation')
              requestAnimationFrame(look)
            })(), true)"""
        )
        began = await screen.js("performance.now()")
        await stage.open()
        await screen.until("!!by('p', 'Step 1499 is done.')")
        shown = await screen.js("performance.now()") - began
        await screen.until("!!by('p', 'And the tyres.')")
        print(f"a conversation of 1500 steps shown again in {shown:.0f} ms")
        assert await screen.js("seen") == {"loading": False}


async def test_screen_an_address_opens_its_session_or_a_new_one_and_goes_back(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        first = await stage.session(wire.Text(text="The basket is ready."))
        screen = stage.screen
        address = stage.http.base_url.join
        await screen.page.call("Page.navigate", url=str(address(f"/car/{first}")))
        await screen.until("!!by('p', 'The basket is ready.')")
        await screen.page.call("Page.reload")
        await screen.until("!!by('p', 'The basket is ready.')")

        # A project alone asks for a new session of it, whose address takes the place of that one.
        await screen.page.call("Page.navigate", url=str(address("/car")))
        await screen.until(f"/^\\/car\\/(?!{first}$)/.test(location.pathname)")
        await screen.until("!!by('h2', 'New session')")
        made = await screen.js("location.pathname")
        assert len((await stage.http.get("/api/sessions")).json()) == 2

        await screen.press("by('nav button', 'Fill the basket.')")
        await screen.until(f"location.pathname === '/car/{first}'")
        await screen.js("(history.back(), true)")
        await screen.until(f"location.pathname === {made!r} && !!by('h2', 'New session')")
        await screen.js("(history.back(), true)")
        await screen.until("!!by('p', 'The basket is ready.')")
        assert len((await stage.http.get("/api/sessions")).json()) == 2


@pytest.mark.parametrize(("turns", "slow"), [(150, False), (24, True)])
async def test_screen_a_long_session_opens_at_its_end_while_its_pictures_still_arrive(
    tmp_path: Path, turns: int, slow: bool
) -> None:
    async with staged(tmp_path) as stage:
        said: list[wire.Event] = []
        for turn in range(turns):
            shot = base64.b64encode(png(260, 120 + 12 * (turn % 9), turn)).decode()
            media = [wire.Media(mime="image/png", data=shot)]
            call = f"c{turn}"
            said += [
                wire.ToolCall(call_id=call, tool="computer", input={"action": "screenshot"}),
                wire.ToolResult(call_id=call, output="Taken.", media=media),
                wire.MediaShared(note=f"Step {turn}.", media=media),
                wire.Text(text=f"Step {turn} is done.\n\n- one\n- two"),
            ]
        session = await stage.session(*said)
        screen = stage.screen
        # On a link that takes its time the pictures arrive one after another, after the
        # words. On a quick one they arrive in bursts, while the chat is still moving.
        if slow:
            link = {"offline": False, "latency": 60, "downloadThroughput": 400_000}
            await screen.page.call("Network.enable")
            await screen.page.call("Network.emulateNetworkConditions", uploadThroughput=-1, **link)
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()

        box = "document.querySelector('section .overflow-y-auto')"
        gap = f"gap({box})"
        await screen.until(f"{box}.scrollHeight > {box}.clientHeight * 3")

        async def settled() -> None:
            """Until it stops growing: every picture that was going to load has."""
            height, still = 0, 0
            while still < 30:
                now = await screen.js(f"{box}.scrollHeight")
                height, still = now, still + 1 if now == height else 0
                await asyncio.sleep(0.1)

        await settled()
        loaded = f"[...{box}.querySelectorAll('img')].filter((one) => one.complete).length"
        assert await screen.js(loaded) > 3
        assert await screen.js(gap) <= 2

        # Whoever turns the wheel up to read is left there when more is said below.
        x, y = await screen.js(f"middle({box})")
        await screen.page.call(
            "Input.dispatchMouseEvent", type="mouseWheel", x=x, y=y, deltaX=0, deltaY=-900
        )
        await screen.until(f"{gap} > 500")
        await settled()
        # What they are reading is the first thing said that reaches the middle of the chat:
        # where it is, is where they are.
        items = f"[...{box}.firstElementChild.children]"
        first = f"{items}.find((one) => one.getBoundingClientRect().bottom > {y})"
        await screen.js(f"(window.reading = {first}, true)")
        reading = await screen.js("reading.getBoundingClientRect().top")
        await stage.say(session, wire.Text(text="One more thing.\n\n" + "- and another\n" * 30))
        await screen.until("!!by('p', 'One more thing.')")
        await settled()
        assert abs(await screen.js("reading.getBoundingClientRect().top") - reading) <= 2
        assert await screen.js(gap) > 500

        # Back at the end by their own hand, they are followed again.
        await screen.page.call(
            "Input.dispatchMouseEvent", type="mouseWheel", x=x, y=y, deltaX=0, deltaY=90000
        )
        await screen.until(f"{gap} <= 2")
        await stage.say(session, wire.Text(text="And the last.\n\n" + "- and another\n" * 30))
        await screen.until("!!by('p', 'And the last.')")
        await settled()
        assert await screen.js(gap) <= 2


async def test_screen_the_start_leads_back_to_the_sessions_touched_last(tmp_path: Path) -> None:
    async with staged(tmp_path) as stage:
        made = [await stage.session(wire.Text(text=f"Job {n} is done.")) for n in range(7)]
        for n, session in enumerate(made):
            await stage.http.patch(f"/api/sessions/{session}", json={"title": f"Job {n}"})
        await stage.http.patch(f"/api/sessions/{made[5]}", json={"archived": True})
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        rows = "[...document.querySelectorAll('main section li button')]"
        await screen.until(f"{rows}.length === 5")
        titles = f"{rows}.map((one) => one.querySelector('.truncate').textContent)"
        assert await screen.js(titles) == ["Job 6", "Job 4", "Job 3", "Job 2", "Job 1"]

        # A title longer than a phone is wide is cut short: nothing pushes the start sideways.
        await stage.http.patch(f"/api/sessions/{made[4]}", json={"title": "A long job " * 5})
        await screen.phone()
        await screen.page.call("Page.reload")
        await screen.until(f"{rows}[1]?.textContent.includes('A long job')")
        main = "document.querySelector('main')"
        assert await screen.js(f"{main}.scrollWidth - {main}.clientWidth") == 0

        # On a phone lying down there is less room than list: the start scrolls to its last row.
        await screen.page.call(
            "Emulation.setDeviceMetricsOverride",
            width=740,
            height=360,
            deviceScaleFactor=1,
            mobile=True,
        )
        await screen.until("innerHeight === 360")
        last = f"{rows}[4].getBoundingClientRect().bottom"
        await screen.until(f"({main}.scrollTop = 1e6, {last} <= innerHeight)", seconds=3)
        assert await screen.js(f"{rows}[4].getBoundingClientRect().height") >= 44
        await screen.tap(f"{rows}[4]")
        await screen.until("!!by('p', 'Job 1 is done.')")


SIGHT = "by('main section', 'Sessions in sight')"
CARDS = f"[...({SIGHT}?.querySelectorAll('li:has([aria-current])') ?? [])]"
SHOWN = f"{CARDS}.findIndex((one) => one.querySelector('[aria-current=true]'))"
# Where the chat, its parts and the cards are in each frame, and what flies over them.
PLACES = """(window.places = new Set(), (function look() {
  const parts = document.querySelectorAll('main > div > *, main section > *, main ul > li')
  places.add(JSON.stringify([...parts].map((one) => {
    const { x, y, width, height } = one.getBoundingClientRect()
    return [x, y, width, height].map(Math.round)
  })))
  for (const { effect } of document.getAnimations())
    if (effect.pseudoElement) places.add(effect.pseudoElement)
  requestAnimationFrame(look)
})(), 1)"""


async def test_screen_sessions_of_several_projects_are_followed_from_one_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    left = SessionLoad(session="gone", processes=90, cpu=2, memory=2**32, busiest="blender")
    monkeypatch.setattr(Machine, "_sessions", staticmethod(lambda *_: [left]))
    async with staged(tmp_path) as stage:
        made = [await stage.session(wire.Text(text=f"Job {n} is done. " * 12)) for n in range(6)]
        for n, session in enumerate(made):
            await stage.http.patch(f"/api/sessions/{session}", json={"title": f"Job {n}"})
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.press("by('nav button', 'Control')")
        await screen.press("by('main button', 'Add sessions')")
        for n in range(6):
            await screen.press(f"by('[role=dialog] button', 'Job {n}')")
        await screen.press("by('[role=dialog] button', 'Close')")
        await screen.page.call("Page.reload")
        # In sight is not read: only the session whose chat is shown is, and it has no more to say.
        await screen.until(f"{CARDS}.filter((one) => /is done/.test(one.textContent)).length === 5")

        # The chat takes one half and the cards the other, whatever is said in them.
        told = "by('main section span', 'A closed session left')"
        assert await screen.until(f"{told} && {told}.scrollWidth === {told}.clientWidth")
        halves = "[...document.querySelector('main').firstElementChild.children]"
        widths = await screen.js(f"{halves}.map((one) => one.getBoundingClientRect().width)")
        assert abs(widths[0] - widths[1]) <= 1
        spills = f"{CARDS}.filter((one) => one.firstChild.scrollHeight > one.clientHeight).length"
        assert await screen.js(spills) == 0

        await screen.js(PLACES)
        await screen.press(f"{CARDS}[3].querySelector('button')")
        await screen.until(f"{SHOWN} === 3")
        await screen.until("document.activeElement.matches('textarea')")
        # One takes the place of another where it stands: nothing on the page moves.
        await screen.until("document.getAnimations().length === 0")
        assert await screen.js("places.size") == 1

        await screen.phone()
        await screen.page.call("Page.reload")
        await screen.until(f"{SHOWN} === 3")
        assert await screen.js("document.documentElement.scrollWidth") == 390
        # Over the chat there is one row, and no more.
        assert await screen.js(f"{SIGHT}.offsetHeight") < 56
        await screen.until(f"{CARDS}[3].getBoundingClientRect().right <= 390")
        await screen.tap(f"{CARDS}[2]")
        await screen.until(f"{SHOWN} === 2")


async def test_screen_a_finger_pulls_the_cards_down_to_half_a_phone_and_back(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        made = [
            await stage.session(wire.Text(text=f"Job {n} is done.\n\n" * 60 + "The end."))
            for n in range(6)
        ]
        screen = stage.screen
        await screen.phone()
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.js(f"localStorage.setItem('wolf.control', '{json.dumps(made)}')")
        # How high the row is in each frame, from the first one.
        await screen.page.call("Page.enable")
        await screen.page.call(
            "Page.addScriptToEvaluateOnNewDocument",
            source="""window.rows = new Set(), (function look() {
              const row = document.querySelector('main section ul')?.closest('section')
              if (row) rows.add(row.offsetHeight)
              requestAnimationFrame(() => setTimeout(look))
            })()""",
        )
        await screen.page.call("Page.navigate", url=f"{stage.http.base_url}/.control")
        await screen.until(f"{SHOWN} === 0 && rows.size")
        share = f"{SIGHT}.offsetHeight / document.querySelector('main').offsetHeight"
        handle = "by('main button', 'Show the cards whole')"
        chat = "document.querySelector('main section .overflow-y-auto:not(ul)')"
        at_end = f"{chat}.scrollHeight - {chat}.scrollTop - {chat}.clientHeight < 2"
        row = await screen.js(share)
        assert row < 0.1
        assert await screen.js("rows.size") == 1

        # Along the row the finger looks for a card, and the row stays one.
        await screen.slide(f"{CARDS}[2]", across=-120)
        await screen.until(f"{SIGHT}.querySelector('ul').scrollLeft > 50")
        assert await screen.js(share) == row

        await screen.slide(f"{CARDS}[2]", down=300)
        await screen.until(f"{share} === 0.5")
        assert await screen.until(at_end)
        seen = f"{CARDS}.every((one) => one.getBoundingClientRect().bottom <= innerHeight / 2 + 48)"
        assert await screen.js(seen)
        # One after another, and they stay there.
        for n in (5, 1):
            await screen.tap(f"{CARDS}[{n}]")
            await screen.until(f"{SHOWN} === {n} && {at_end}")
        assert await screen.js(share) == 0.5

        # The keyboard leaves no room for both, and gives it back.
        size = {"width": 390, "deviceScaleFactor": 1, "mobile": True}
        await screen.page.call("Emulation.setDeviceMetricsOverride", height=460, **size)
        await screen.until(f"{SIGHT}.offsetHeight < 56 && {at_end}")
        await screen.page.call("Emulation.setDeviceMetricsOverride", height=800, **size)
        await screen.until(f"{share} === 0.5")

        await screen.slide(f"{CARDS}[3]", down=-200)
        await screen.until(f"{share} === {row}")
        assert await screen.js(SHOWN) == 1
        await screen.tap(handle)
        await screen.until(f"{share} === 0.5")

        # Cards that do not all fit go by under the finger, and fold once there are no more.
        await screen.page.call("Emulation.setDeviceMetricsOverride", height=600, **size)
        cards = f"{SIGHT}.querySelector('ul')"
        left = f"{cards}.scrollHeight - {cards}.scrollTop - {cards}.clientHeight"
        await screen.until(f"{left} > 20 && {share} === 0.5")
        await screen.slide(f"{CARDS}[3]", down=-150)
        await screen.until(f"{left} < 2")
        assert await screen.js(share) == 0.5
        await screen.slide(f"{CARDS}[3]", down=-150)
        await screen.until(f"{SIGHT}.offsetHeight < 56")


async def test_screen_a_phone_on_its_side_has_the_cards_beside_the_chat(tmp_path: Path) -> None:
    async with staged(tmp_path) as stage:
        asks = wire.QuestionRequest(
            request_id="q",
            questions=[
                wire.Question(question=f"Lots of {what}?", options=[wire.Choice(label="Lots")])
                for what in ("cream", "sugar", "soap", "towels")
            ],
        )
        # As many projects as push the sessions under the end of the screen, in the menu.
        for n in range(12):
            (tmp_path / "projects" / f"a{n}").mkdir()
        made = [await stage.session(asks) for _ in range(6)]
        # A title of one line and a half, as the first words of a job are.
        named = await stage.http.patch(
            f"/api/sessions/{made[0]}",
            json={"title": "Wash the car, dry it and bring it back before nine"},
        )
        named.raise_for_status()
        screen = stage.screen

        async def held(width: int, height: int) -> None:
            await screen.page.call(
                "Emulation.setDeviceMetricsOverride",
                **{"width": width, "height": height, "deviceScaleFactor": 1, "mobile": True},
            )

        await screen.phone()
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.js(f"localStorage.setItem('wolf.control', '{json.dumps(made)}')")
        await held(844, 346)
        await screen.page.call("Page.navigate", url=f"{stage.http.base_url}/.control")
        await screen.until(f"{SHOWN} === 0")
        box = "document.querySelector('main section').getBoundingClientRect()"
        cards = f"{SIGHT}.getBoundingClientRect()"
        # The menu is a drawer there too, and the chat has the most of what it leaves.
        assert await screen.js(f"{box}.x") == 0
        assert await screen.js(f"[{box}.right < {cards}.x, {box}.width > 2 * {cards}.width]") == [
            True,
            True,
        ]
        whole = f"{CARDS}.filter((one) => one.getBoundingClientRect().bottom <= innerHeight)"
        assert await screen.js(f"{whole}.length") >= 6
        spilt = f"{CARDS}.filter((one) => one.getBoundingClientRect().right > innerWidth).length"
        assert await screen.js(spilt) == 0
        await screen.press("by('header button', 'Projects and sessions')")
        await screen.until("document.querySelector('nav').getBoundingClientRect().x === 0")
        await screen.press("by('button', 'Close the menu')")

        # Its keyboard leaves room to write, and the page is where it was once it goes.
        write = "document.querySelector('main textarea').closest('form, div:has(> textarea)')"
        seen = f"{write}.getBoundingClientRect().bottom <= innerHeight"
        for width, high, low in ((844, 346, 170), (390, 780, 440)):
            await held(width, high)
            # The browser looks for the field while the page is still as high as it was.
            await held(width, low)
            await screen.js("(document.querySelector('main textarea').focus(), 1)")
            await screen.until(f"innerHeight === {low} && {seen}")
            assert await screen.js(f"{write}.getBoundingClientRect().top") >= 0
            await held(width, high)
            await screen.js("(document.activeElement.blur(), 1)")
            await screen.until(f"innerHeight === {high} && {seen}")
            assert (
                await screen.js("document.querySelector('header').getBoundingClientRect().y") == 0
            )


async def test_screen_the_cards_take_the_whole_screen_of_a_phone_until_it_is_left(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        made = await stage.session(wire.Text(text="The car is clean."))
        screen = stage.screen
        await screen.phone()
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.js(f"localStorage.setItem('wolf.control', '{json.dumps([made])}')")
        await screen.page.call("Page.reload")
        bar = "document.querySelector('header').offsetHeight"
        whole = f"!!document.fullscreenElement && {bar} === 0"
        ends = f"!document.fullscreenElement && {bar} > 0"

        async def enter() -> None:
            await screen.tap("by('header button', 'Projects and sessions')")
            await screen.until("document.querySelector('nav').getBoundingClientRect().x === 0")
            await screen.tap("by('nav button', 'Control')")
            await screen.until(whole)

        await enter()
        await screen.tap("by('main button', 'Leave the full screen')")
        await screen.until(ends)
        await screen.tap("by('main button', 'Fill the screen')")
        await screen.until(whole)
        # The way out the phone itself has.
        await screen.js("document.exitFullscreen().then(() => 1)")
        await screen.until(f"{ends} && !!by('main button', 'Fill the screen')")
        # It is of this page alone: whoever goes on to the session has the rest back.
        await enter()
        await screen.tap("document.querySelector('main button[aria-label$=\"in full\"]')")
        await screen.until(f"{ends} && !{SIGHT}")


async def test_screen_whoever_asks_comes_up_by_itself_only_while_followed(tmp_path: Path) -> None:
    async with staged(tmp_path) as stage:
        made = [await stage.session(wire.Text(text=f"Job {n} is done.")) for n in range(2)]
        screen = stage.screen
        for session in made:
            await stage.http.patch(f"/api/sessions/{session}", json={"title": "Wash"})
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.js(f"(localStorage.setItem('wolf.control', '{json.dumps(made)}'), 1)")
        await screen.page.call("Page.navigate", url=f"{stage.http.base_url}/.control")
        await screen.until(f"{SHOWN} === 0")
        # Both read, so nobody needs the person yet.
        await screen.press(f"{CARDS}[1].querySelector('button')")
        await screen.until(f"{SHOWN} === 1")
        await screen.press(f"{CARDS}[0].querySelector('button')")
        await screen.until(f"{SHOWN} === 0 && !by('main button', '1 need you')")
        auto = "document.querySelector('main [role=switch]')"
        place = await screen.until(f"middle({auto})")

        prompt = {"type": "prompt", "text": "Now the tyres."}
        await stage.http.post(f"/api/sessions/{made[1]}/commands", json=prompt)
        # Smooth, each card at work has the browser draw sixty times a second.
        turning = "getComputedStyle(document.querySelector('main li .animate-spin'))"
        await screen.until("!!document.querySelector('main li .animate-spin')")
        assert (await screen.js(f"{turning}.animationTimingFunction")).startswith("steps(")
        ask = wire.PermissionRequest(request_id="p1", tool="Bash", input={"command": "wash"})
        stage.engine.session.queue.put_nowait(ask)
        # Who waits is told, and nothing the person was about to press moves for it.
        await screen.until("!!by('main button', '1 need you')")
        assert await screen.js(f"middle({auto})") == place
        await asyncio.sleep(1.5)
        assert await screen.js(SHOWN) == 0
        await screen.press(auto)
        await screen.until(f"{SHOWN} === 1 && !!by('main button', 'Allow')", seconds=4)


async def test_screen_a_folded_project_is_still_folded_when_the_page_is_opened_again(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        await stage.session()
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        project, session = "by('nav button', 'car')", "by('nav button', 'Fill the basket.')"
        await screen.until(f"!!{session}")
        await screen.press(project)
        await screen.until(f"!{session}")

        await screen.page.call("Page.reload")
        # Folded, it says how many sessions it holds: by then they have all arrived.
        await screen.until(f"{project}?.textContent.endsWith('1')")
        assert await screen.js(f"{project}.getAttribute('aria-expanded')") == "false"
        assert not await screen.js(f"!!{session}")


async def test_screen_a_pinned_project_goes_first_and_is_still_first_when_opened_again(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        await stage.http.post("/api/projects", json={"name": "alley"})
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        listed = (
            "[...document.querySelectorAll('nav button[aria-expanded]:not([aria-label])')]"
            ".map((one) => one.textContent).join()"
        )
        await screen.until(f"{listed} === 'alley,car'")
        # Its buttons show under the pointer, or while the row holds the focus.
        await screen.js("(by('nav button', 'car').focus(), true)")
        await screen.press("by('nav button', 'Pin car')")
        await screen.until(f"{listed} === 'car,alley'")

        await screen.page.call("Page.reload")
        await screen.until(f"{listed}.includes('alley')")
        assert await screen.js(listed) == "car,alley"
        assert await screen.js("!!by('nav button', 'Unpin car')")


@pytest.mark.parametrize("name", ["Fill the basket.", "car"])
async def test_screen_one_tap_on_more_shows_the_rest_of_a_row_and_more_stays_under_the_finger(
    tmp_path: Path, name: str
) -> None:
    async with staged(tmp_path) as stage:
        await stage.session()
        screen = stage.screen
        await screen.phone()
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.tap("by('header button', 'Projects and sessions')")
        await screen.until("document.querySelector('nav').getBoundingClientRect().left === 0")
        more = f"by('nav button', 'More for {name}')"
        box = f"(({{ left, top }}) => [left, top])({more}.getBoundingClientRect())"
        held = await screen.js(box)
        rename, pin = f"by('nav button', 'Rename {name}')", f"by('nav button', 'Pin {name}')"
        # A finger focuses what it touches: that alone brings nothing out.
        await screen.js(f"({more}.focus(), true)")
        assert await screen.js(f"!{pin}.offsetParent")

        await screen.tap(more)
        await screen.until(f"!!{rename}?.offsetParent")
        assert await screen.js(f"{more}.getAttribute('aria-expanded')") == "true"
        assert await screen.js(box) == held
        # What comes out comes out on the side of the name, the pin first.
        assert await screen.js(
            f"{pin}.getBoundingClientRect().right <= {rename}.getBoundingClientRect().left"
        )


LISTED = """[...document.querySelectorAll('nav li > div > button[aria-expanded]:not([aria-label])')]
  .map((row) => row.textContent)"""


async def test_screen_the_projects_go_as_chosen_and_by_hand_are_dragged_or_moved_with_a_finger(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        for name in ("boat", "house"):
            await stage.http.post("/api/projects", json={"name": name})
        await stage.session(wire.Text(text="The basket is ready."))
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.until("!!by('nav button', 'house')")
        assert await screen.js(LISTED) == ["boat", "car", "house"]

        async def order(by: str) -> None:
            await screen.press("by('[role=combobox]', 'Order of the projects')")
            await screen.press(f"by('[role=option]', {by!r})")
            # A select lets nothing under it be pressed until it has closed.
            await screen.until("getComputedStyle(document.body).pointerEvents !== 'none'")

        await order("Last activity")
        await screen.until(f'JSON.stringify({LISTED}) === \'["car","boat","house"]\'')
        await order("Manual")

        # A project dragged with the mouse onto another takes its place.
        dragged: list[dict[str, Any]] = []
        screen.page.heard = lambda method, params: (
            dragged.append(params["data"]) if method == "Input.dragIntercepted" else None
        )
        await screen.page.call("Input.setInterceptDrags", enabled=True)
        # Held by its name: pressed, a row shows its buttons, which then stand at its end.
        x, y = await screen.until("middle(by('nav button', 'house').querySelector('.truncate'))")
        to_x, to_y = await screen.until("middle(by('nav button', 'car'))")
        mouse = "Input.dispatchMouseEvent"
        await screen.page.call(mouse, type="mouseMoved", x=x, y=y)
        await screen.page.call(
            mouse, type="mousePressed", x=x, y=y, button="left", buttons=1, clickCount=1
        )
        for step in range(1, 6):
            at_y = y + (to_y - y) * step / 5
            await screen.page.call(mouse, type="mouseMoved", x=x, y=at_y, button="left", buttons=1)
            await asyncio.sleep(0.02)
        for _ in range(100):
            if dragged:
                break
            await asyncio.sleep(0.02)
        for kind in ("dragEnter", "dragOver", "drop"):
            await screen.page.call(
                "Input.dispatchDragEvent", type=kind, x=to_x, y=to_y, data=dragged[0]
            )
        await screen.page.call(mouse, type="mouseReleased", x=to_x, y=to_y, button="left")
        await screen.until(f'JSON.stringify({LISTED}) === \'["house","car","boat"]\'')

        # On a phone, by the buttons behind More; and the order is there the next time.
        await screen.phone()
        await screen.page.call("Page.reload")
        await screen.tap("by('header button', 'Projects and sessions')")
        await screen.until("document.querySelector('nav').getBoundingClientRect().left === 0")
        assert await screen.js(LISTED) == ["house", "car", "boat"]
        await screen.tap("by('nav button', 'More for boat')")
        await screen.tap("by('nav button', 'Move boat up')")
        # A tool used puts the rest away: the name moved is there to read in its new place.
        await screen.until("by('nav button', 'More for boat').ariaExpanded === 'false'")
        name = "by('nav button', 'boat').querySelector('.truncate')"
        assert await screen.js(f"{name}.scrollWidth <= {name}.clientWidth")
        # Out in full, with both ways to move, the buttons of a row still fit the drawer.
        await screen.tap("by('nav button', 'More for boat')")
        await screen.until("!!by('nav button', 'Move boat down')?.offsetParent")
        listing = "document.querySelector('nav ul')"
        assert await screen.js(f"{listing}.scrollWidth <= {listing}.clientWidth")
        # And none of them is drawn over the next: what does not fit is not drawn.
        boat = "by('nav button', 'More for boat').closest('.group')"
        assert await screen.js(
            f"[...{boat}.querySelectorAll('button')].every(b => b.scrollWidth <= b.clientWidth)"
        )
        await screen.until(f'JSON.stringify({LISTED}) === \'["house","boat","car"]\'')


async def test_screen_a_session_archived_from_its_row_waits_in_the_archive_until_brought_back(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        session = await stage.session()
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        row = "by('nav button', 'Fill the basket.')"
        await screen.until(f"!!{row}")
        await screen.js(f"({row}.focus(), true)")
        await screen.press("by('nav button', 'Archive Fill the basket.')")

        await screen.until(f"!{row}")
        shelf = "by('nav button', 'Archived, 1')"
        await screen.page.call("Page.reload")
        await screen.press(shelf)
        await screen.until(f"!!{row}")
        await screen.js(f"({row}.focus(), true)")
        await screen.press("by('nav button', 'Bring back Fill the basket.')")
        await screen.until(f"!{shelf}")
        assert await screen.js(f"!!{row}")
        back = (await stage.http.get(f"/api/sessions/{session}")).json()
        assert back["archived"] is False


async def test_screen_an_archived_project_is_read_from_the_archive_and_stays_there(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        await stage.session(wire.Text(text="The car is clean."))
        await stage.http.patch("/api/projects/car", json={"archived": True})
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.press("by('nav button', 'Archived, 1')")
        await screen.press("by('nav button', 'car')")
        await stage.open()
        await screen.until("!!by('p', 'The car is clean.')")
        assert await screen.js("!!by('[role=status]', 'Archived: here to read')")
        assert await screen.js("!document.querySelector('textarea')")
        await asyncio.sleep(0.5)
        assert (await stage.http.get("/api/projects")).json() == [
            {"name": "car", "archived": True, "owner": "admin", "members": []}
        ]

        await screen.press("by('[role=status] button', 'Bring back')")
        await screen.until("!!document.querySelector('textarea')")
        assert (await stage.http.get("/api/projects")).json() == [
            {"name": "car", "archived": False, "owner": "admin", "members": []}
        ]


@pytest.mark.parametrize("phone", [False, True])
async def test_screen_a_temporary_chat_ends_when_the_person_leaves_it(
    tmp_path: Path, phone: bool
) -> None:
    async with staged(tmp_path) as stage:
        kept = await stage.session()
        screen = stage.screen
        if phone:
            await screen.phone(320)
        press = screen.tap if phone else screen.press
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        toggle = "by('header button', 'Temporary chat')"

        async def started() -> str:
            await screen.until("!!by('section', 'Session in Temporary chat')")
            listed = (await stage.http.get("/api/sessions")).json()
            (chat,) = [one["id"] for one in listed if one["project"] is None]
            return str(chat)

        async def ended(chat: str) -> None:
            for _ in range(200):
                listed = (await stage.http.get("/api/sessions")).json()
                if chat not in [one["id"] for one in listed]:
                    return
                await asyncio.sleep(0.05)
            raise AssertionError("the chat outlived the person who left it")

        await press(toggle)
        chat = await started()
        assert await screen.js("document.querySelectorAll('header [role=meter]').length") == 2
        assert await screen.js(f"{toggle}.getBoundingClientRect().right <= innerWidth")
        await stage.say(chat, wire.Text(text="Call it Nautilus."))
        await screen.until("!!by('p', 'Call it Nautilus.')")
        assert (
            await screen.js("document.querySelector('nav').innerText.split('basket').length") == 2
        )
        await press(toggle)
        await ended(chat)
        await screen.until("location.pathname === '/' && !!by('main', 'Where you left off')")

        await press(toggle)
        chat = await started()
        await screen.js("(history.back(), true)")
        await ended(chat)

        await press(toggle)
        chat = await started()
        await screen.page.call("Page.navigate", url="about:blank")
        await ended(chat)
        assert [one["id"] for one in (await stage.http.get("/api/sessions")).json()] == [kept]


async def test_screen_a_session_renamed_in_its_row_is_listed_under_its_new_name(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        session = await stage.session()
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        row = "by('nav button', 'Fill the basket.')"
        await screen.until(f"!!{row}")
        # Its buttons show under the pointer, or while the row holds the focus.
        await screen.js(f"({row}.focus(), true)")
        await screen.press("by('nav button', 'Rename Fill the basket.')")
        # The field opens with the old name selected: what is typed takes its place.
        await screen.until("document.activeElement?.value === 'Fill the basket.'")
        await screen.page.call("Input.insertText", text="The Bonnie situation")
        await screen.page.call(
            "Input.dispatchKeyEvent", type="keyDown", key="Enter", windowsVirtualKeyCode=13
        )

        await screen.until("!!by('nav button', 'The Bonnie situation')")
        named = (await stage.http.get(f"/api/sessions/{session}")).json()
        assert named["title"] == "The Bonnie situation"


async def test_screen_the_browser_is_seen_whole_and_steady_and_pressed_where_it_shows(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        await stage.session()
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        await screen.press("by('button', 'Show the panel of this session')")
        await screen.press("by('button', 'Watch the browser')")
        await stage.go("health")

        tab = (await stage.remote.tabs())[0]["id"]
        remote = await stage.remote.attach(tab)
        loaded = "document.readyState === 'complete' && location.pathname === '/health'"
        for _ in range(200):
            if (await remote.call("Runtime.evaluate", expression=loaded))["result"]["value"]:
                break
            await asyncio.sleep(0.05)
        await remote.call("Runtime.evaluate", expression=REMOTE)
        await screen.js(PROBE)

        # Where the picture is, and the room it was given.
        shape = (
            "(({ x, y, width, height }, room) => ({ x, y, width, height, room: [room.width, "
            f"room.height] }}))({PICTURE}.getBoundingClientRect(), "
            f"{PICTURE}.parentElement.getBoundingClientRect())"
        )
        waits: list[float] = []
        for fits in (True, False):
            if not fits:
                await screen.press("by('button', 'Fit the page to this view')")
            await remote.call(
                "Runtime.evaluate", expression="document.body.style.background = 'white'"
            )
            await screen.until("probe.mark && !probe.now")
            await screen.js("probe.greenAt = 0")
            await asyncio.sleep(1)

            # It fills the room it is given, in the shape of the page: never smaller, never bent.
            seen = await screen.js(shape)
            page = await remote.call("Page.getLayoutMetrics")
            wide = (
                page["cssVisualViewport"]["clientWidth"] / page["cssVisualViewport"]["clientHeight"]
            )
            assert abs(seen["width"] / seen["height"] - wide) < 0.03, (fits, seen)
            fits = min(seen["room"][0] - seen["width"], seen["room"][1] - seen["height"])
            assert 0 <= fits <= 1.5, (fits, seen)

            # A press on the mark, where the picture shows it, lands on the mark.
            await screen.js("probe.frames = probe.blank = 0")
            mark = await screen.js("probe.mark")
            at = (seen["x"] + mark[0] * seen["width"], seen["y"] + mark[1] * seen["height"])
            await screen.press_at(*at)
            await screen.until("probe.greenAt")
            pressed = await remote.call(
                "Runtime.evaluate", expression="JSON.stringify(window.pressed.splice(0))"
            )
            assert json.loads(pressed["result"]["value"]) == [True], fits
            waits.append(await screen.js("probe.greenAt - probe.pressedAt"))

            # While the page moves the picture is never missing, not for one frame.
            await asyncio.sleep(2)
            drawn = await screen.js("[probe.frames, probe.blank]")
            assert drawn[0] > 60 and drawn[1] == 0, (fits, drawn)

        print(
            f"\npress to picture: {statistics.median(waits):.0f} ms, at worst {max(waits):.0f} ms"
        )
        assert max(waits) < 500

        # Tabs left behind are closed from here.
        for _ in range(3):
            await remote.call("Target.createTarget", url="about:blank")
        await screen.until("document.querySelectorAll('[aria-label=Tabs] [role=tab]').length === 4")
        assert len(await stage.remote.tabs()) == 4
        for place in (2, 0):
            tab = f"document.querySelectorAll('[aria-label=Tabs] [role=tab]')[{place}]"
            await screen.press(tab)
            await screen.until(f"{tab}?.ariaSelected === 'true'")
        await screen.press("by('button', 'Close the other tabs')")
        for _ in range(100):
            if len(await stage.remote.tabs()) == 1:
                break
            await asyncio.sleep(0.05)
        assert len(await stage.remote.tabs()) == 1
        await remote.close()


# A page to put a hand on: a line of text, a slider, a field, and more below than fits.
HANDS = """document.documentElement.innerHTML = `<body style="margin:0;font:24px sans-serif">
  <p id=line style="margin:0;position:absolute;left:40px;top:40px">The Bonnie situation is real</p>
  <input id=slide type=range value=0 min=0 max=100
    style="margin:0;position:absolute;left:40px;top:120px;width:300px">
  <textarea id=field style="position:absolute;left:40px;top:200px;width:300px;height:80px">
  </textarea><div style="height:9000px;width:10px"></div></body>`; field.value = ''; 'ready'"""


async def test_screen_a_hand_on_the_browser_drags_selects_writes_and_stops_when_it_stops(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        await stage.session()
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        await screen.press("by('button', 'Show the panel of this session')")
        await screen.press("by('button', 'Watch the browser')")
        await stage.go("health")
        remote = Screen(await stage.remote.attach((await stage.remote.tabs())[0]["id"]))
        await remote.until("location.pathname === '/health' && document.readyState === 'complete'")
        await remote.js(f"(() => {{ {HANDS.rsplit(';', 1)[0]} }})()")
        # The page has the size of its room: a point of one is the same point of the other.
        await screen.until(f"{PICTURE}.getBoundingClientRect().width > 0")
        await remote.until("innerWidth < 1000")
        await asyncio.sleep(0.5)
        left, top = await screen.js(f"(({{ x, y }}) => [x, y])({PICTURE}.getBoundingClientRect())")

        async def mouse(kind: str, x: float, y: float, clicks: int = 0, held: str = "none") -> None:
            at = {"x": left + x, "y": top + y, "button": held, "clickCount": clicks}
            await screen.page.call("Input.dispatchMouseEvent", type=kind, **at)

        async def drag(*points: tuple[float, float]) -> None:
            await mouse("mouseMoved", *points[0])
            await mouse("mousePressed", *points[0], 1, "left")
            for point in points[1:]:
                await mouse("mouseMoved", *point, 0, "left")
                await asyncio.sleep(0.03)
            await mouse("mouseReleased", *points[-1], 1, "left")

        await drag((90, 55), (150, 56), (200, 56), (250, 56))
        assert "onnie" in await remote.until("String(getSelection())")
        await drag((48, 128), (150, 128), (250, 128), (330, 128))
        await remote.until("+slide.value > 80")
        # Let go outside the picture, it is let go.
        await drag((330, 128), (200, 128), (200, -60))
        await mouse("mouseMoved", 60, 128)
        await asyncio.sleep(0.2)
        assert await remote.js("+slide.value") > 30

        for clicks in (1, 2):
            await mouse("mousePressed", 110, 55, clicks, "left")
            await mouse("mouseReleased", 110, 55, clicks, "left")
        await remote.until("String(getSelection()).trim() === 'Bonnie'")

        # What a keyboard writes by another way than one key each: AltGr, and an accent.
        await mouse("mousePressed", 100, 230, 1, "left")
        await mouse("mouseReleased", 100, 230, 1, "left")
        await remote.until("document.activeElement === field")
        key = {"key": "@", "code": "Digit2", "windowsVirtualKeyCode": 50, "modifiers": 0}
        await screen.page.call("Input.dispatchKeyEvent", type="keyDown", text="@", **key)
        await screen.page.call("Input.dispatchKeyEvent", type="keyUp", **key)
        await screen.page.call(
            "Input.imeSetComposition", text="\u00b4", selectionStart=1, selectionEnd=1
        )
        await screen.page.call("Input.insertText", text="á")
        await remote.until("field.value === '@á'")

        # The page stops when the hand does: nothing it asked for waits in a queue.
        for _ in range(120):
            await screen.page.call(
                "Input.dispatchMouseEvent", type="mouseWheel", x=left + 300, y=top + 350, deltaX=0,
                deltaY=60,
            )  # fmt: skip
        stopped = time.monotonic()
        await remote.until("scrollY > 5000")
        await remote.js(
            """new Promise((still) => { let was = -1; const look = setInterval(() => {
              if (was === scrollY) { clearInterval(look); still(true) } was = scrollY }, 250) })"""
        )
        assert time.monotonic() - stopped < 1.5
        await remote.page.close()


# What a page asks for with windows of its own, which are in no picture.
ASKS = """document.documentElement.innerHTML = `<body style="margin:0;font:24px sans-serif">
  <button id=asks style="position:absolute;left:40px;top:40px;width:200px;height:40px"
    onclick="this.textContent = prompt('Who solves problems?', 'Wolf')">Ask</button>
  <select id=list style="position:absolute;left:40px;top:120px;width:200px;height:40px"
    onchange="asks.textContent = this.value"><option>Black</option>
    <optgroup label="Lots of"><option>Cream</option><option>Sugar</option></optgroup></select>
  </body>`; 'ready'"""


async def test_screen_what_a_page_asks_and_its_lists_are_answered_over_its_picture(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        await stage.session()
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        await screen.press("by('button', 'Show the panel of this session')")
        await screen.press("by('button', 'Watch the browser')")
        await stage.go("health")
        remote = Screen(await stage.remote.attach((await stage.remote.tabs())[0]["id"]))
        await remote.until("location.pathname === '/health' && document.readyState === 'complete'")
        await remote.js(f"(() => {{ {ASKS.rsplit(';', 1)[0]} }})()")
        await screen.until(f"{PICTURE}.getBoundingClientRect().width > 0")
        await remote.until("innerWidth < 1000")
        await asyncio.sleep(0.5)
        left, top = await screen.js(f"(({{ x, y }}) => [x, y])({PICTURE}.getBoundingClientRect())")

        # A dialog comes at once, and holds the page until the person answers it.
        await screen.press_at(left + 100, top + 60)
        pressed = time.monotonic()
        await screen.until("!!document.querySelector('[role=alertdialog] input')")
        assert time.monotonic() - pressed < 1
        await screen.page.call("Input.insertText", text="Winston")
        await screen.enter()
        await remote.until("asks.textContent === 'Winston'")
        await screen.until("!document.querySelector('[role=alertdialog]')")

        # A list opens under where it is on the picture, and the page hears what was picked.
        await screen.press_at(left + 100, top + 140)
        option = "[...document.querySelectorAll('[role=option]')].at(-1)"
        await screen.until(f"{option}?.textContent === 'Sugar'")
        await asyncio.sleep(0.3)
        box = "document.querySelector('[role=listbox]').getBoundingClientRect()"
        x, y = await screen.js(f"(({{ x, y }}) => [x, y])({box})")
        assert abs(x - left - 40) < 12 and 0 <= y - top - 160 < 24
        await screen.press(option)
        await remote.until("asks.textContent === 'Sugar'")
        # The keys go on to the page, to the list pressed, a moment after the list is gone.
        await screen.until("document.activeElement.ariaLabel === 'Write into the page'")
        up = {"key": "ArrowUp", "code": "ArrowUp", "windowsVirtualKeyCode": 38}
        await screen.page.call("Input.dispatchKeyEvent", type="rawKeyDown", **up)
        await screen.page.call("Input.dispatchKeyEvent", type="keyUp", **up)
        await remote.until("asks.textContent === 'Cream'")
        await remote.page.close()


# A field that fills the page of the server browser, with something written in it.
FIELD = """document.body.innerHTML = '<textarea id=field style="width:100vw;height:100vh;'
  + 'font:32px sans-serif">The Bonnie situation</textarea>'; 'ready'"""


@pytest.mark.parametrize("modifier", [2, 4], ids=["control", "command"])
async def test_screen_what_is_copied_in_the_browser_is_the_persons_to_paste_and_back(
    tmp_path: Path, modifier: int
) -> None:
    async with staged(tmp_path) as stage:
        await stage.session()
        screen = stage.screen
        origin = str(stage.http.base_url).rstrip("/")
        clipboard = ["clipboardReadWrite", "clipboardSanitizedWrite"]
        await screen.page.call("Browser.grantPermissions", origin=origin, permissions=clipboard)
        await screen.page.call("Page.navigate", url=origin)
        await stage.open()
        await screen.press("by('button', 'Show the panel of this session')")
        await screen.press("by('button', 'Watch the browser')")
        await stage.go("health")
        health: list[dict[str, Any]] = []
        for _ in range(100):
            health = [tab for tab in await stage.remote.tabs() if tab["url"].endswith("/health")]
            if health:
                break
            await asyncio.sleep(0.05)
        remote = await stage.remote.attach(health[0]["id"])
        typed = "document.getElementById('field')?.value"
        holds = "navigator.clipboard.readText().then((held) => held === {!r})".format

        async def remotely(expression: str) -> Any:
            said = await remote.call("Runtime.evaluate", expression=expression, returnByValue=True)
            return said["result"].get("value")

        async def shortcut(key: str, *commands: str) -> None:
            """The key with Control, or with Command on a Mac, whose own browser does `commands`."""
            code, held = f"Key{key.upper()}", {"modifiers": modifier, "commands": list(commands)}
            for kind in ("rawKeyDown", "keyUp"):
                await screen.page.call(
                    "Input.dispatchKeyEvent",
                    type=kind,
                    key=key,
                    code=code,
                    windowsVirtualKeyCode=ord(key.upper()),
                    **held,
                )

        for _ in range(100):
            if await remotely("location.pathname === '/health'"):
                break
            await asyncio.sleep(0.05)
        await remotely(FIELD)
        await screen.until(f"{PICTURE}.getBoundingClientRect().width > 0")
        await screen.press(PICTURE)
        for _ in range(100):
            if await remotely("document.activeElement.id === 'field'"):
                break
            await asyncio.sleep(0.05)

        await shortcut("a")
        await shortcut("c")
        await screen.until(holds("The Bonnie situation"))
        assert await remotely(typed) == "The Bonnie situation"

        await screen.js("navigator.clipboard.writeText(' and the car').then(() => true)")
        await remotely("field.setSelectionRange(field.value.length, field.value.length)")
        await shortcut("v", "paste")
        for _ in range(100):
            if await remotely(typed) == "The Bonnie situation and the car":
                break
            await asyncio.sleep(0.05)
        assert await remotely(typed) == "The Bonnie situation and the car"

        await shortcut("a")
        await shortcut("x")
        await screen.until(holds("The Bonnie situation and the car"))
        assert await remotely(typed) == ""
        await remote.close()


async def test_screen_the_terminal_of_a_session_runs_what_is_typed_and_hands_its_output_over(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        screen = stage.screen
        await stage.session(wire.Text(text="Done."))
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        await screen.press("by('button', 'Show the panel of this session')")
        await screen.press("by('button', 'Open the terminal')")
        await screen.until(f"{ROWS}.includes('car$')")
        assert await screen.js("by('[role=tab]', 'Terminal').getAttribute('aria-selected')")
        # Its field takes the keys, as a press on it gives it them.
        await screen.js(f"document.querySelector(`{TERMINAL} textarea`).focus() ?? true")
        # A line longer than the terminal is wide: it goes over as the one line it is.
        await screen.page.call(
            "Input.insertText", text="printf 'x%.0s' {1..400}; echo; echo answer-$((6*7))"
        )
        await screen.page.call("Input.dispatchKeyEvent", type="char", text="\r")
        await screen.until(f"{ROWS}.includes('answer-42')")
        # Nothing picked out of it: what it shows goes to the message, and nothing is sent.
        await screen.press("by('button', 'Send to the session')")
        message = "document.querySelector(`textarea[aria-label='Message']`).value"
        written = await screen.until(f"{message}.includes('answer-42') && {message}")
        assert written.startswith("```\n") and written.endswith("\n```")
        assert "\n" + "x" * 400 + "\nanswer-42" in written
        # Closed and opened again, it is the same shell, and it shows what it said.
        await screen.press("by('button', 'Close what is beside the chat')")
        await screen.until(f"!document.querySelector(`{TERMINAL}`)")
        await screen.press("by('button', 'Show the panel of this session')")
        await screen.press("by('button', 'Open the terminal')")
        await screen.until(f"{ROWS}.includes('answer-42')")


async def test_screen_a_command_handed_over_waits_at_the_prompt_for_the_key_of_the_person(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        screen = stage.screen
        handed = wire.CommandSuggested(command="echo ran-$((6*7))", note="It needs your hand.")
        await stage.session(handed, wire.Text(text="Run it, please."))
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        await screen.until("!!by('p', 'It needs your hand.')")
        await screen.press("by('button', 'Open in the terminal')")
        await screen.until(f"{ROWS}.includes('car$ echo ran-$((6*7))')")
        await asyncio.sleep(0.5)
        assert "ran-42" not in await screen.js(ROWS)
        # The terminal has the keys: the one that runs it is the person's.
        await screen.enter()
        await screen.until(f"{ROWS}.includes('ran-42')")
        # Into a program open in the shell, nothing is written: the person is told why.
        await screen.js(f"document.querySelector(`{TERMINAL} textarea`).focus() ?? true")
        await screen.page.call("Input.insertText", text="cat")
        await screen.enter()
        await asyncio.sleep(0.3)
        await screen.press("by('button', 'Open in the terminal')")
        await screen.until("!!by('[role=alert]', 'A program is open in the terminal')")


async def test_screen_a_session_given_the_browser_later_shows_it_and_hands_it_over(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        made = await stage.http.post("/api/sessions", json={"project": "car", "browser": ""})
        session = str(made.json()["id"])
        await stage.say(session)
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()

        await screen.press("by('button', 'Browser of this session')")
        await screen.press("by('[role=option]', 'server')")
        await screen.until("by('button', 'Browser of this session').textContent.includes('server')")
        # The list it was picked from lets go of the page once it is gone.
        await screen.until("getComputedStyle(document.body).pointerEvents !== 'none'")
        await screen.press("by('button', 'Show the panel of this session')")
        await screen.press("by('button', 'Watch the browser')")
        await stage.go("health")
        assert await screen.js("!!by('button', 'Just watch')")


async def test_screen_a_browser_signed_out_of_claude_asks_for_a_sign_in_that_only_people_get(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        session = await stage.session()
        screen = stage.screen

        async def driven() -> bool:
            """What a page of the server browser is told: whether the browser is driven."""
            tab = await stage.remote.visit(str(stage.http.base_url.join("health")))
            page = await stage.remote.attach(tab)
            try:
                return bool(await Screen(page).js("navigator.webdriver"))
            finally:
                await page.close()
                await stage.remote.shut(tab)

        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        await stage.remote.open()
        assert await driven()
        # This browser has no Claude extension: what it would say, signed out, is said for it.
        stage.remote.signed_in = False
        stage.remote.changed()

        # Said in the chat, with nothing else to open or take: one press does it all.
        await screen.until("!!by('[role=alert]', 'signed out of Claude')")
        await screen.press("by('[role=alert] button', 'Sign in')")
        await screen.until("!!by('[role=status]', 'Open for you to sign in')")
        assert await screen.js("!!by('button', 'Just watch')")
        assert not await driven()
        # Not asked again while it is open for that.
        assert await screen.js("!by('[role=alert]', 'signed out of Claude')")

        # An agent that needs it has it started again, saying it is driven.
        await stage.say(session)
        assert await driven()
        await screen.until("!by('[role=status]', 'Open for you to sign in')")


async def test_screen_the_browser_of_the_server_draws_its_pages_whatever_its_screen_does() -> None:
    profile = Path(tempfile.mkdtemp(prefix="wolf-screen-", dir=Path.home())) / "own"
    # As a deployment starts it, with none of the flags of these scenarios.
    browser = ManagedBrowser(COMMAND, profile)
    try:
        await browser.open()
        page = Screen(await browser.attach(await browser.visit("data:text/html,<h1>Wolf</h1>")))
        frames = """new Promise((done) => {
          let drawn = 0; const draw = () => { drawn++; requestAnimationFrame(draw) }; draw();
          setTimeout(() => done(drawn), 1000) })"""
        assert await page.js(frames) > 30
        assert await page.js("!!document.createElement('canvas').getContext('webgl')")
        assert await page.js("[screen.width, screen.height].join()") == "1440,900"
        await page.page.close()
    finally:
        await browser.close()
        shutil.rmtree(profile.parent, ignore_errors=True)


async def test_screen_the_browser_of_the_server_opens_with_an_error_nobody_can_dismiss() -> None:
    profile = Path(tempfile.mkdtemp(prefix="wolf-screen-", dir=Path.home())) / "own"
    # An extension that is not there any more: a message box, on a screen nobody sees.
    browser = ManagedBrowser([*COMMAND, f"--load-extension={profile / 'gone'}"], profile)
    try:
        await browser.open()
        assert browser.running
    finally:
        await browser.close()
        shutil.rmtree(profile.parent, ignore_errors=True)


async def test_screen_a_browser_an_earlier_run_left_open_is_taken_over_with_its_tabs() -> None:
    profile = Path(tempfile.mkdtemp(prefix="wolf-screen-", dir=Path.home())) / "left"
    first = ManagedBrowser([*COMMAND, *HEADLESS], profile)
    try:
        await first.open()
        # Started with no page of its own: none is there until somebody goes somewhere.
        assert await first.tabs() == []
        await first.visit("https://example.com/")
        # The API restarts: the browser, in a group of its own, does not go with it.
        again = ManagedBrowser([*COMMAND, *HEADLESS], profile)
        await again.open()
        assert [tab["url"] for tab in await again.tabs()] == ["https://example.com/"]
        await again.close()
        # It lets go of its profile a moment before its process is seen to end.
        assert first._process is not None
        await asyncio.wait_for(first._process.wait(), 5)
    finally:
        await first.close()
        shutil.rmtree(profile.parent, ignore_errors=True)


async def test_screen_the_head_of_a_chat_names_project_and_session_and_never_spills(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        session = await stage.session()
        title = "Clean the trunk, the seats and the floor mats before the boss arrives"
        await stage.http.patch(f"/api/sessions/{session}", json={"title": title[:60]})
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.press("by('nav button', 'Clean the trunk')")
        path = "by('nav', 'Where this session is')"
        await screen.until(f"{path} && {path}.textContent === 'car' + {title[:60]!r}")

        await screen.page.call(
            "Emulation.setDeviceMetricsOverride",
            width=360,
            height=740,
            deviceScaleFactor=1,
            mobile=True,
        )
        fits = (
            f"(({{ right }}, room) => right <= room.right + 0.5)({path}.getBoundingClientRect(), "
            f"{path}.closest('header').getBoundingClientRect())"
        )
        assert await screen.until(fits)
        # The session gives way, the short name of the project does not.
        name, project = f"{path}.querySelector('h2')", f"{path}.querySelector('li span.truncate')"
        assert await screen.js(f"{name}.scrollWidth > {name}.clientWidth")
        assert await screen.js(f"{project}.scrollWidth <= {project}.clientWidth")
        panel = "by('button', 'Show the panel').getBoundingClientRect().left"
        assert await screen.js(f"{path}.getBoundingClientRect().right <= {panel}")


async def test_screen_a_message_sent_takes_the_chat_to_its_end_from_wherever_it_was_read(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        said = [wire.Text(text=f"Step {turn}.\n\n" + "- a line\n" * 12) for turn in range(20)]
        await stage.session(*said)
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        box = "document.querySelector('section .overflow-y-auto')"
        await screen.until(f"{box}.scrollHeight > {box}.clientHeight * 3 && gap({box}) <= 2")

        x, y = await screen.js(f"middle({box})")
        await screen.page.call(
            "Input.dispatchMouseEvent", type="mouseWheel", x=x, y=y, deltaX=0, deltaY=-1500
        )
        await screen.until(f"gap({box}) > 1000")
        await asyncio.sleep(1.2)
        await screen.press("by('textarea', '')")
        await screen.page.call("Input.insertText", text="Now the tyres.")
        await screen.press("by('button', 'Send')")
        await screen.until("!!by('p', 'Now the tyres.')")
        await screen.until(f"gap({box}) <= 2", seconds=3)


@pytest.mark.parametrize("anchoring", [True, False])
async def test_screen_what_came_before_loads_as_the_reader_goes_up_and_a_button_leads_back(
    tmp_path: Path, anchoring: bool
) -> None:
    async with staged(tmp_path) as stage:
        said = [wire.Text(text=f"Step {n} is done.\n\n- one\n- two") for n in range(400)]
        session = await stage.session(*said)
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        await screen.until("!!by('p', 'Step 399 is done.')")
        box = "document.querySelector('section .overflow-y-auto')"
        items = f"[...{box}.firstElementChild.children]"
        await screen.until(f"gap({box}) <= 2")
        if not anchoring:
            # As in a browser that does not keep in place what is read by itself.
            await screen.js(f"({box}.style.overflowAnchor = 'none', true)")
        back = "by('button', 'Go to the end')"
        assert await screen.js(f"!{back}")
        drawn = await screen.js(f"{items}.length")
        assert drawn < 100

        x, y = await screen.js(f"middle({box})")
        for _ in range(12):
            # A turn of the wheel moves what is read by that much, whatever is drawn above it.
            await screen.js(
                f"(window.reading = {items}.find((one) => "
                f"one.getBoundingClientRect().bottom > {y}), true)"
            )
            top = await screen.js("reading.getBoundingClientRect().top")
            await screen.page.call(
                "Input.dispatchMouseEvent", type="mouseWheel", x=x, y=y, deltaX=0, deltaY=-800
            )
            await screen.until(f"reading.getBoundingClientRect().top - {top} >= 798", seconds=3)
            await asyncio.sleep(0.15)
            assert abs(await screen.js("reading.getBoundingClientRect().top") - top - 800) <= 2
        assert await screen.js(f"{items}.length") >= drawn + 60

        # It says there is more, over the chat and clear of the message, and leads there.
        assert await screen.js(f"{back}.getAttribute('aria-label')") == "Go to the end"
        await stage.say(session, wire.Text(text="And the tyres."))
        await screen.until("!!by('button', 'Go to the end: there is more')")
        over = f"{back}.getBoundingClientRect().bottom"
        assert await screen.js(f"{over} < {box}.getBoundingClientRect().bottom")

        # It is out of the way of a reader who stands still: what is under it can be pressed.
        shown = f"getComputedStyle({back}).opacity"
        under = f"{back}.contains(document.elementFromPoint(...middle({back})))"
        await screen.until(f"{shown} === '0'", seconds=4)
        assert not await screen.js(under)
        await screen.page.call(
            "Input.dispatchMouseEvent", type="mouseWheel", x=x, y=y, deltaX=0, deltaY=100
        )
        await screen.until(f"{shown} === '1' && {under}", seconds=1)
        await screen.press(back)
        await screen.until(f"gap({box}) <= 2 && !{back}", seconds=3)
        assert await screen.js("!!by('p', 'And the tyres.')")


async def test_screen_nothing_said_in_a_chat_is_wider_than_a_phone(tmp_path: Path) -> None:
    async with staged(tmp_path) as stage:
        link = "https://example.com/" + "a-very-long-path-segment/" * 8
        table = "| Licence | Stars | Last commit | Verdict |\n| --- | --- | --- | --- |\n" + (
            "| MIT | 12000 | two weeks ago | **Yes**, the first choice for this project |\n" * 3
        )
        call = "c1"
        await stage.session(
            wire.ToolCall(
                call_id=call,
                tool="mcp__claude-in-chrome__a_tool_with_a_name_longer_than_any_phone_is_wide",
                input={"command": "ls " + "/very/long/path" * 10},
            ),
            wire.ToolResult(call_id=call, output="x" * 400),
            wire.Text(text=f"Read {link} and `{'src/' * 30}main.py`.\n\n{table}"),
        )
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        await stage.screen.until("!!by('td', 'two weeks ago')")
        await screen.page.call(
            "Emulation.setDeviceMetricsOverride",
            width=360,
            height=740,
            deviceScaleFactor=1,
            mobile=True,
        )
        await screen.js(
            "(document.querySelectorAll('details').forEach((one) => one.open = true), 1)"
        )
        box = "document.querySelector('section .overflow-y-auto')"
        await screen.until(f"!!{box}.querySelector('details[open] pre')")
        await asyncio.sleep(0.5)
        assert await screen.js(f"{box}.scrollWidth - {box}.clientWidth") == 0


async def test_screen_a_block_of_code_is_taken_with_one_press_of_a_mouse_or_a_finger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # With no window a browser says it has no mouse, and nothing answers to one over it.
    mouse = "primaryHoverType=2,availableHoverTypes=2,primaryPointerType=4,availablePointerTypes=4"
    monkeypatch.setitem(globals(), "HEADLESS", (*HEADLESS, f"--blink-settings={mouse}"))
    async with staged(tmp_path) as stage:
        line = "wax --on --off " * 20
        await stage.session(wire.Text(text=f"Run this:\n\n```sh\ncd car\n{line}\n```"))
        screen, origin = stage.screen, str(stage.http.base_url).rstrip("/")
        clipboard = ["clipboardReadWrite", "clipboardSanitizedWrite"]
        await screen.page.call("Browser.grantPermissions", origin=origin, permissions=clipboard)
        await screen.page.call("Page.navigate", url=origin)
        await stage.open()
        code, button = "document.querySelector('section pre')", "by('section button', 'Cop')"
        shown = f"getComputedStyle({button}).opacity"
        await screen.until(f"!!{code}")
        assert await screen.js(shown) == "0"
        x, y = await screen.js(f"middle({code})")
        await screen.page.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
        await screen.until(f"{shown} === '1'")
        holds = f"navigator.clipboard.readText().then((held) => held === {f'cd car\n{line}'!r})"
        await screen.press(button)
        await screen.until(f"!!by('section button', 'Copied') && {holds}")

        # A finger has nothing to hold over it: it is there, and no code ends under it.
        await screen.page.call("Page.reload")
        await screen.phone()
        await screen.until(f"!!{code} && {shown} === '1'")
        await screen.js("navigator.clipboard.writeText('').then(() => true)")
        await screen.tap(button)
        await screen.until(holds)
        await screen.js(f"({code}.scrollLeft = 1e6, true)")
        end = f"{code}.firstElementChild.getBoundingClientRect().right"
        assert await screen.js(f"{end} <= {button}.getBoundingClientRect().left + 0.5")


@pytest.mark.parametrize("width", [390, 320])
async def test_screen_the_bar_under_the_message_is_one_row_on_a_phone(
    tmp_path: Path, width: int
) -> None:
    async with staged(tmp_path, Offered(*[USAGE] * 50), "The browser of the server room") as stage:
        await stage.session(wire.Text(text="Ready."))
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        await screen.until("!!by('[role=radio]', 'High')")
        await screen.page.call(
            "Emulation.setDeviceMetricsOverride",
            width=width,
            height=740,
            deviceScaleFactor=1,
            mobile=True,
        )
        bar = "document.querySelector('textarea').nextElementSibling"
        await screen.until(f"{bar}.getBoundingClientRect().width < {width}")
        rows = await screen.js(
            f"""[...{bar}.querySelectorAll('button:not([role=radio])')].map((one) =>
              (({{ top, bottom, left, right }}) => ({{ top, bottom, left, right,
                name: one.getAttribute('aria-label') }}))(one.getBoundingClientRect()))"""
        )
        send = next(row for row in rows if row["name"] == "Send")
        middle = (send["top"] + send["bottom"]) / 2
        for row in rows:
            assert abs((row["top"] + row["bottom"]) / 2 - middle) <= 0.5, row
        # Nothing spills out of the bar or over its neighbour.
        edge = await screen.js(f"{bar}.getBoundingClientRect().right")
        assert send["right"] <= edge
        for one, after in itertools.pairwise(rows):
            assert one["right"] <= after["left"] + 0.5, (one, after)


@pytest.mark.parametrize("finger", [False, True])
async def test_screen_enter_sends_under_a_mouse_and_starts_a_line_under_a_finger(
    tmp_path: Path, finger: bool
) -> None:
    async with staged(tmp_path) as stage:
        await stage.session(wire.Text(text="Ready."))
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        if finger:
            await screen.page.call("Emulation.setTouchEmulationEnabled", enabled=True)
        field = "document.querySelector('textarea')"
        await screen.js(f"({field}.focus(), true)")
        await screen.page.call("Input.insertText", text="Clean the car.")
        await screen.enter()
        if finger:
            await screen.page.call("Input.insertText", text="Then the house.")
            await screen.until(f"{field}.value === 'Clean the car.\\nThen the house.'")
            assert not await screen.js("!!by('p', 'Clean the car.')")
        else:
            await screen.until("!!by('p', 'Clean the car.')")
            assert await screen.js(f"{field}.value") == ""


async def test_screen_a_message_half_written_waits_for_its_session_through_a_reload(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        await stage.session()
        other = await stage.session()
        await stage.http.patch(f"/api/sessions/{other}", json={"title": "The Bonnie situation"})
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        field = "document.querySelector('textarea')"
        await screen.js(f"({field}.focus(), true)")
        await screen.page.call("Input.insertText", text="Clean the car.")

        await screen.press("by('nav button', 'The Bonnie situation')")
        await screen.until("!!by('h2', 'The Bonnie situation')")
        assert await screen.js(f"{field}.value") == ""
        await screen.page.call("Page.reload")
        await stage.open()
        await screen.until(f"{field}.value === 'Clean the car.'")

        await screen.js(f"({field}.focus(), true)")
        await screen.enter()
        await screen.until("!!by('p', 'Clean the car.')")
        await screen.page.call("Page.reload")
        await stage.open()
        assert await screen.js(f"{field}.value") == ""


async def test_screen_a_message_sent_while_the_agent_works_waits_its_turn_and_reads_in_place(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        session = await stage.session(wire.Text(text="Ready."))
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        prompt = {"type": "prompt", "text": "Wash the car."}
        await stage.http.post(f"/api/sessions/{session}/commands", json=prompt)
        await screen.until("!!by('p', 'Working')")

        field = "document.querySelector('textarea')"
        await screen.js(f"({field}.focus(), true)")
        await screen.page.call("Input.insertText", text="Wax it too.")
        await screen.enter()
        await screen.until("!!by('p', 'Queued')")
        assert await screen.js(f"{field}.value") == ""
        assert await screen.js("!!by('button', 'Stop')")
        waiting = stage.engine.session.received[-1]
        assert isinstance(waiting, wire.Prompt) and waiting.queued

        for event in (wire.Text(text="Washed."), wire.PromptTaken(prompt_id=waiting.id)):
            stage.engine.session.queue.put_nowait(event)
        await screen.until("!by('p', 'Queued')")
        # Taken in after what the agent said before it, it reads there.
        said = "[...document.querySelectorAll('section p')].map((one) => one.textContent)"
        assert await screen.js(f"{said}.filter((one) => /^(Washed|Wax it)/.test(one))") == [
            "Washed.",
            "Wax it too.",
        ]
        stage.engine.session.queue.put_nowait(wire.TurnFinished(outcome="completed"))
        await screen.until("!by('p', 'Working')")


async def test_screen_a_prompt_edited_or_retried_branches_and_each_version_comes_back(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        await stage.session(wire.Text(text="Basket full."))
        screen, engine = stage.screen, stage.engine
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()

        shown = "getComputedStyle(by('button', 'Edit').parentElement).opacity === '1'"

        async def act(name: str) -> None:
            """The message touched, with nothing to hover it, then one of the things it offers."""
            await screen.press("by('p', 'Fill the')")
            await screen.until(shown if name in ("Edit", "Retry") else "true")
            await screen.press(f"by('button', {name!r})")

        async def answer(text: str, version: str) -> None:
            """Once the version is there, its engine answers `text`."""
            await screen.until(f"!!by('span', {version!r})")
            for event in (wire.Text(text=text), wire.TurnFinished(outcome="completed")):
                engine.session.queue.put_nowait(event)
            await screen.until(f"!!by('p', {text!r}) && !by('p', 'Working')")

        # What it offers stays out of the way until the message is touched.
        await screen.until("!!by('button', 'Edit')")
        assert not await screen.js(shown)
        await act("Edit")
        field = "by('textarea', 'Edit')"
        await screen.js(f"({field}.select(), true)")
        await screen.page.call("Input.insertText", text="Fill the box.")
        await screen.press("by('form button[type=submit]', 'Send')")
        await answer("Box full.", "Version 2 of 2")
        assert engine.opened[-1][0].rewind is not None
        assert not await screen.js("!!by('p', 'Basket full.')")

        await act("Earlier version")
        await screen.until("!!by('p', 'Basket full.') && !by('p', 'Box full.')")
        assert await screen.js("by('span', 'Version 1 of 2')?.textContent") == "1/2"

        await act("Retry")
        await screen.press("by('button', 'Conversation only')")
        await answer("Basket full again.", "Version 3 of 3")
        assert not await screen.js("!!by('p', 'Basket full.')")


async def test_screen_the_chat_says_for_how_long_the_agent_has_been_working(tmp_path: Path) -> None:
    async with staged(tmp_path) as stage:
        session = await stage.session(wire.Text(text="Ready."))
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        prompt = {"type": "prompt", "text": "Wash the car."}
        await stage.http.post(f"/api/sessions/{session}/commands", json=prompt)
        working = "by('p', 'Working')?.querySelector('time')?.textContent"
        first = await screen.until(f"/^\\d+s$/.test({working} ?? '') && {working}")
        await screen.until(f"{working} !== {first!r}", seconds=3)
        stage.engine.session.queue.put_nowait(wire.TurnFinished(outcome="completed"))
        await screen.until("!by('p', 'Working')")


async def test_screen_a_sub_agent_is_followed_in_the_panel_and_kept_out_of_the_chat(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        agent = {"description": "Compare the prices of the tyres", "prompt": "Find cheap tyres."}
        await stage.session(
            wire.ToolCall(call_id="c1", tool="Agent", input=agent),
            wire.TaskStarted(
                task_id="a1",
                kind="agent",
                description="Compare the prices of the tyres",
                call_id="c1",
                agent="general-purpose",
            ),
            wire.Text(text="Three shops found.", parent="c1"),
            wire.ContextReported(used=50_000, limit=200_000, model="claude-haiku-4-5", parent="c1"),
            wire.ContextReported(used=96_700, limit=967_000, model="claude-opus-5-5"),
            wire.Text(text="It is on it."),
        )
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        await screen.until("!!by('p', 'It is on it.')")
        assert not await screen.js("!!by('section p', 'Three shops found.')")
        meter = "document.querySelector('section > header [role=meter]')"
        assert await screen.js(f"{meter}.getAttribute('aria-valuenow')") == "90"

        await screen.press("by('button', 'Show the panel of this session')")
        card = "by('aside li button', 'Compare the prices of the tyres')"
        text = await screen.until(f"{card}?.textContent")
        assert "Haiku 4.5 · general-purpose" in text
        assert "75%" in text
        title = f"{card}.querySelector('.truncate')"
        assert await screen.js(f"{title}.scrollWidth <= {title}.clientWidth")
        await screen.press(card)
        await screen.until("!!by('aside p', 'Three shops found.')")
        await screen.press("by('button', 'Back to the panel')")
        await screen.until("!!by('aside h3', 'Sub-agents and tasks')")


async def test_screen_the_symbol_of_a_button_sits_in_its_middle(tmp_path: Path) -> None:
    async with staged(tmp_path, Offered(*[USAGE] * 50)) as stage:
        await stage.session(wire.Text(text="Ready."))
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        await screen.until("!!by('button', 'Send')")
        await screen.page.call("Input.insertText", text="Clean the car.")
        off = await screen.js(
            """[...document.querySelectorAll('button')]
              .filter((one) => !one.innerText.trim())
              .filter((one) => one.querySelector(':scope > :only-child > svg'))
              .filter((one) => {
                const [button, symbol] = [one, one.querySelector('svg')]
                  .map((box) => box.getBoundingClientRect())
                const x = symbol.x + symbol.width / 2 - button.x - button.width / 2
                const y = symbol.y + symbol.height / 2 - button.y - button.height / 2
                return symbol.width > 0 && Math.hypot(x, y) > 0.5
              })
              .map((one) => one.getAttribute('aria-label'))"""
        )
        assert off == []


FFMPEG = shutil.which("ffmpeg")


def film(path: Path, seconds: int) -> bytes:
    """A film of the test picture, long enough not to arrive whole at once."""
    filter_ = f"testsrc=size=320x180:rate=25:duration={seconds}"
    encode = ["-c:v", "libvpx", "-b:v", "400k", "-y", str(path)]
    assert FFMPEG is not None
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", filter_, *encode], check=True)  # noqa: S603
    return path.read_bytes()


# Takes the film to a second and says where it went, once it is there to be played.
SEEK = """new Promise((done) => {
  const film = document.querySelector('video');
  const tell = () => done(film.currentTime);
  film.addEventListener('seeked', tell, { once: true });
  setTimeout(tell, 5000);
  film.currentTime = SECOND;
})"""


@pytest.mark.skipif(FFMPEG is None, reason="no ffmpeg to make the film")
async def test_screen_a_film_handed_over_plays_again_from_wherever_the_person_takes_it(
    tmp_path: Path,
) -> None:
    data = base64.b64encode(film(tmp_path / "film.webm", 30)).decode()
    shared = wire.MediaShared(media=[wire.Media(mime="video/webm", name="film.webm", data=data)])
    async with staged(tmp_path) as stage:
        await stage.session(shared)
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        await screen.until("document.querySelector('video')?.readyState >= 1")
        for second in (29.5, 1, 15):
            went = await screen.js(SEEK.replace("SECOND", str(second)))
            assert abs(went - second) < 0.5, f"asked for {second}s, it went to {went}s"


@pytest.mark.skipif(FFMPEG is None, reason="no ffmpeg to make the film")
async def test_screen_a_film_played_under_a_finger_leaves_the_message_unfocused(
    tmp_path: Path,
) -> None:
    data = base64.b64encode(film(tmp_path / "film.webm", 3)).decode()
    shared = wire.MediaShared(media=[wire.Media(mime="video/webm", name="film.webm", data=data)])
    async with staged(tmp_path) as stage:
        await stage.session(shared)
        screen = stage.screen
        await screen.page.call("Emulation.setTouchEmulationEnabled", enabled=True)
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        await screen.until("document.querySelector('video')?.readyState >= 1")
        # A phone raises its keyboard for whatever field holds the focus once the page wakes it,
        # as a film leaving the whole screen does: no field may hold it untouched.
        writing = "document.activeElement === document.querySelector('textarea')"
        assert not await screen.js(writing)
        await screen.tap("document.querySelector('video')")
        await screen.js("document.querySelector('video').play().then(() => true)")
        await screen.js("(document.querySelector('video').pause(), true)")
        assert not await screen.js(writing)


async def test_screen_a_chart_is_drawn_where_it_is_scrolled_to_and_kept_for_the_next_visit(
    tmp_path: Path,
) -> None:
    # Only what is written down is counted.
    async with staged(tmp_path, data=tmp_path / "data") as stage:
        await stage.session(wire.Text(text="Ready."))
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        swarm = "by('section', 'The swarm')"
        await screen.press("by('nav button', 'Analytics')")
        await screen.until(f"!!{swarm}")
        # Its card holds its place, with nothing drawn in it.
        assert await screen.js(f"{swarm}.getBoundingClientRect().height > 300")
        assert not await screen.js(f"{swarm}.querySelector('svg[role=img]')")
        await screen.js(f"{swarm}.scrollIntoView()")
        drawn = await screen.until(f"{swarm}.querySelector('svg[role=img]')?.clientWidth")
        assert drawn == await screen.js(
            f"{swarm}.querySelector('svg[role=img]').closest('[data-chart]').clientWidth"
        )
        await screen.press("by('nav button', 'Health')")
        await screen.until("!!by('section', 'Processes')")
        # Back on them, the numbers of before are there within two frames of the press.
        assert await screen.js(
            """new Promise((done) => {
              by('nav button', 'Analytics').click();
              const shown = () => done(!!by('section', 'Token city'));
              requestAnimationFrame(() => requestAnimationFrame(shown));
            })"""
        )


async def test_screen_what_moves_on_the_health_of_the_machine_moves_in_steps(
    tmp_path: Path,
) -> None:
    # A dot that fades smoothly has the browser draw sixty times a second for as long as it is
    # looked at, and nothing on the screen says so.
    async with staged(tmp_path) as stage:
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.press("by('nav button', 'Health')")
        await screen.until("document.querySelectorAll('main [role=meter]').length > 3")
        moving = await screen.until(
            """(() => {
              const effects = document.getAnimations().map(({ effect }) => effect)
              const loops = effects.filter((one) => one.getTiming().iterations === Infinity)
              const slides = effects.filter((one) => one.target.closest('main [role=meter]'))
              return loops.length && slides.length && [
                ...loops.map((one) => one.getKeyframes()[0].easing),
                ...slides.map((one) => one.getTiming().easing),
              ]
            })()"""
        )
        assert [easing for easing in moving if not easing.startswith("steps(")] == []


# The stream of the machine in the hands of a test: `tell(tick)` gives the page the last reading
# with its processes in another order, some gone and others come, and says where that left it.
MACHINE = """
const Stream = WebSocket;
WebSocket = class extends Stream {
  set onmessage(hear) {
    if (!this.url.includes('/machine?')) return void (super.onmessage = hear);
    super.onmessage = ({ data }) => {
      super.onmessage = null;
      const reading = JSON.parse(data);
      window.tell = async (tick) => {
        const processes = Array.from({ length: 31 - (tick * 3) % 7 }, (_, at) => ({
          pid: 1000 + at, name: `process-${at}`, command: `process-${at} --work`,
          user: 'wolf', cpu: ((at + tick * 2) % 31) / 31, memory: 1e6 * (at + 1),
        }));
        hear({ data: JSON.stringify({ ...reading, at: reading.at + tick, processes }) });
        for (let frame = 0; frame < 3; frame++) await new Promise(requestAnimationFrame);
        const page = document.querySelector('main');
        const list = page.querySelector('section[aria-label=Processes]').getBoundingClientRect();
        return [page.scrollTop, list.top, list.height].map(Math.round);
      };
      window.tell(0);
    };
  }
};
"""


async def test_screen_the_page_stays_where_it_was_scrolled_to_while_processes_come_and_go(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path) as stage:
        screen = stage.screen
        await screen.page.call("Page.enable")
        await screen.page.call("Page.addScriptToEvaluateOnNewDocument", source=MACHINE)
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.press("by('nav button', 'Health')")
        processes = "by('section', 'Processes')"
        await screen.until(f"{processes}?.querySelectorAll('tbody tr').length === 10")
        seen: dict[str, list[list[int]]] = {}
        for name, down in {"ten": 150, "all": 450, "all, to its end": 5000}.items():
            if name == "all":
                await screen.js(f"{processes}.querySelector('button[aria-expanded]').click()")
            await screen.js(f"{processes}.scrollIntoView()")
            await screen.js(f"document.querySelector('main').scrollBy(0, {down})")
            seen[name] = [await screen.js(f"tell({tick})") for tick in range(12)]
        assert {name: places for name, places in seen.items() if places != places[:1] * 12} == {}


async def test_screen_the_number_of_a_tile_stays_on_one_line_and_whole(tmp_path: Path) -> None:
    async with staged(tmp_path) as stage:
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.press("by('nav button', 'Analytics')")
        await screen.until("document.querySelectorAll('main li > p[aria-label]').length === 6")
        # Past the run of the number up to its value, which would write over the one put here.
        await asyncio.sleep(1.2)
        # Where the tiles are narrowest: beside the sidebar, and in two columns on a phone.
        for width in (320, 768, 1280):
            await screen.page.call(
                "Emulation.setDeviceMetricsOverride",
                width=width,
                height=800,
                deviceScaleFactor=1,
                mobile=False,
            )
            shown = await screen.js(
                """[...document.querySelectorAll('main li > p[aria-label]')].map((number) => {
                  number.textContent = '128h 28m';
                  const line = parseFloat(getComputedStyle(number).lineHeight);
                  const whole = number.scrollWidth <= number.clientWidth;
                  return whole && number.clientHeight < 1.5 * line;
                })"""
            )
            assert shown == [True] * 6, width


def worked(root: Path, days: int) -> FakeEngine:
    """An engine whose projects began `days` ago and spent the most today at midnight."""
    engine = FakeEngine(*[USAGE] * 50)
    midnight = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    engine.spends = [
        wire.Spend(
            cwd=str(root / "projects" / project),
            hour=int((midnight - timedelta(days=ago)).timestamp()),
            model="claude-opus-5-5",
            replies=1,
            tokens=wire.Tokens(input=0, output=output, cache_read=0, cache_write=0),
        )
        for project, ago, output in (
            ("car", days - 1, 1_000_000),
            ("car", 0, 168_500_000),
            *((f"a-project-of-long-name-{number}", 0, 900_000) for number in range(5)),
        )
    ]
    return engine


@pytest.mark.parametrize("days", [1, 30, 150])
async def test_screen_what_a_chart_says_on_a_phone_stays_in_its_card_and_apart(
    tmp_path: Path, days: int
) -> None:
    # The most was spent where the city has the least room for its name: its right corner.
    async with staged(tmp_path, worked(tmp_path, days)) as stage:
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.press("by('nav button', 'Analytics')")
        await screen.press("by('[role=radio]', 'All')")
        await screen.phone(360)
        # What stands in relief has its names over it: those only have to be whole.
        for title, flat in {
            "Token city": True,
            "Token river": True,
            "The podium": False,
            "The clock": False,
        }.items():
            card = f"by('section', '{title}')"
            await screen.until(f"!!{card}")
            await screen.js(f"{card}.scrollIntoView()")
            await screen.until(f"{card}.querySelectorAll('svg[role=img] text').length > 1")
            misplaced = await screen.js(
                f"""(() => {{
                  const chart = {card}.querySelector('svg[role=img]');
                  const clips = getComputedStyle(chart).overflow !== 'visible';
                  const room = (clips ? chart : {card}).getBoundingClientRect();
                  const top = chart.getBoundingClientRect().top;
                  const said = [...{card}.querySelectorAll('svg[role=img] text')]
                    .map((one) => [one.textContent, one.getBoundingClientRect()]);
                  const apart = (one, other) => one.right <= other.left || other.right <= one.left
                    || one.bottom <= other.top || other.bottom <= one.top;
                  return said.filter(([, box], index) =>
                    // The width of a glyph is rounded: under half a pixel nothing is cut.
                    box.left < room.left - .5 || box.right > room.right + .5 || box.top < top - .5
                    || {json.dumps(flat)}
                      && said.slice(index + 1).some(([, other]) => !apart(box, other)),
                  ).map(([text]) => text);
                }})()"""
            )
            assert misplaced == [], title


async def test_screen_what_a_finger_presses_stays_to_be_read_until_it_presses_elsewhere(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path, worked(tmp_path, 30)) as stage:
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.press("by('nav button', 'Analytics')")
        await screen.phone(360)

        async def read(shown: str) -> str:
            """What it says once the finger is long gone, whole on the screen."""
            await screen.until(f"!!{shown}")
            await asyncio.sleep(0.6)
            says = await screen.js(
                f"""(() => {{
                  const box = {shown}?.getBoundingClientRect();
                  return box && box.left >= 0 && box.right <= innerWidth && {shown}.innerText;
                }})()"""
            )
            assert says, shown
            return str(says)

        limit = "document.querySelector('[data-slot=tooltip-content]')"
        for window in ("5 hours", "Week"):
            await screen.tap(f"by('[role=meter]', '{window}')")
            assert "80%" in await read(limit)
        title = "by('section', 'Token city').querySelector('h3')"
        await screen.tap(title)
        await screen.until(f"!{limit}")

        for name, mark in {
            "Token city": "g.rise-up",
            "Token river": "path",
            "The podium": "g.rise-up",
            "The clock": "g.rise-up:nth-of-type(90)",
        }.items():
            card = f"by('section', '{name}')"
            await screen.js(f"{card}.scrollIntoView()")
            await screen.tap(f"{card}.querySelector('svg[role=img] {mark}')")
            await read(f"{card}.querySelector('[role=status]')")
            await screen.tap(f"{card}.querySelector('h3')")
            await screen.until(f"!{card}.querySelector('[role=status]')")

        podium = "by('section', 'The podium')"
        await screen.js(f"{podium}.scrollIntoView()")
        await screen.tap(f"{podium}.querySelector('svg[role=img] g.rise-up')")
        await read(f"{podium}.querySelector('[role=status]')")
        # What is read stands out from the rest, which sinks.
        columns = f"[...{podium}.querySelectorAll('svg[role=img] g.rise-up')]"
        shown = await screen.js(f"{columns}.map((one) => Number(one.getAttribute('opacity')))")
        assert shown == [1, *[0.4] * 5]
        river = "by('section', 'Token river')"
        await screen.js(f"{river}.scrollIntoView()")
        chart, readout = (
            f"{river}.querySelector('{one}')" for one in ("svg[role=img]", "[role=status]")
        )
        await screen.slide(chart, across=40)
        before = await read(readout)
        # One at a time, whichever chart it is of.
        assert await screen.js("document.querySelectorAll('section [role=status]').length") == 1
        await screen.slide(chart, across=100)
        after = await read(readout)
        assert after != before
        # The page is scrolled with a finger on the chart, away from what it reads.
        top = await screen.js("document.querySelector('main').scrollTop")
        await screen.slide(chart, down=-120)
        assert await screen.js("document.querySelector('main').scrollTop") > top
        assert await read(readout) == after


async def test_screen_the_analytics_become_a_picture_to_copy_or_download(tmp_path: Path) -> None:
    async with staged(tmp_path, worked(tmp_path, 30)) as stage:
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.page.call(
            "Browser.grantPermissions",
            permissions=["clipboardReadWrite", "clipboardSanitizedWrite"],
        )
        await screen.press("by('nav button', 'Analytics')")
        await screen.press("by('main button', 'Share')")
        await screen.until("by('[role=dialog] button', 'Download')?.disabled === false")
        picture = "document.querySelector('[role=dialog] canvas')"
        assert await screen.js(f"[{picture}.width, {picture}.height]") == [2400, 1350]

        # The title, the city and the band with the address are drawn, each in its place.
        drawn = await screen.js(
            f"""(() => {{
              const canvas = document.createElement('canvas');
              [canvas.width, canvas.height] = [2400, 1350];
              const pen = canvas.getContext('2d');
              pen.drawImage({picture}, 0, 0);
              const [title, city, band] =
                [[110, 80, 640, 130], [1100, 320, 1240, 800], [0, 1220, 2400, 130]].map((box) => {{
                  const dots = pen.getImageData(...box).data;
                  let yellow = 0;
                  for (let at = 0; at < dots.length; at += 4)
                    if (dots[at] > 150 && dots[at + 1] > 110 && dots[at + 2] < 90) yellow++;
                  return yellow / (dots.length / 4);
                }});
              return {{ title, city, band }};
            }})()"""
        )
        assert drawn["title"] > 0.2
        assert drawn["city"] > 0
        assert 0.7 < drawn["band"] < 0.99

        await screen.press("by('[role=dialog] button', 'Copy the picture')")
        await screen.until("!!by('[role=dialog] button', 'Copied')")
        copied = await screen.js(
            """navigator.clipboard.read()
              .then(([one]) => one.getType('image/png')).then(({ size }) => size)"""
        )
        assert copied > 10_000

        fits = """[...document.querySelectorAll('[role=dialog], [role=dialog] :is(canvas, button)')]
          .map((one) => one.getBoundingClientRect())
          .every((box) => box.left >= 0 && box.right <= innerWidth && box.bottom <= innerHeight)"""
        await screen.press("by('[role=radio]', 'Portrait')")
        await screen.until(f"{picture}.width === 1440 && {picture}.height === 1800")
        assert await screen.js(fits)
        await screen.phone(360)
        assert await screen.js(fits)


SPOKEN = "document.querySelector('textarea').value"


async def test_screen_what_the_person_says_is_written_as_they_say_it_and_sent(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path, voice=Transcriber(HEARS)) as stage:
        session = await stage.session(wire.Text(text="Done."))
        screen = stage.screen
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        await screen.press("by('button', 'Say it')")
        await screen.until(f"{SPOKEN}.startsWith('Clean the car')")
        drawn = "document.querySelector('[role=group] canvas')"
        await screen.until(
            f"{drawn}.getContext('2d').getImageData(0, 0, {drawn}.width, {drawn}.height)"
            ".data.some((dot) => dot > 0)"
        )
        await screen.press("by('button', 'Send what I said')")
        await screen.until(f"!!by('button', 'Say it') && {SPOKEN} === ''")
        prompt = stage.engine.session.received[-1]
        assert isinstance(prompt, wire.Prompt)
        assert prompt.text.startswith("Clean the car") and prompt.text in LINE
        assert (await stage.http.get(f"/api/sessions/{session}")).json()["state"] == "busy"


async def test_screen_on_a_phone_what_was_said_is_kept_to_read_over_or_forgotten(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path, voice=Transcriber(HEARS)) as stage:
        session = await stage.session(wire.Text(text="Done."))
        screen = stage.screen
        await screen.phone(width=320)
        await screen.page.call(
            "Page.navigate", url=str(stage.http.base_url.join(f"/car/{session}"))
        )
        await screen.tap("by('button', 'Say it')")
        await screen.until(f"{SPOKEN}.startsWith('Clean the car')")
        outside = await screen.js(
            "[...by('[role=group]', 'I am listening').children]"
            ".filter((one) => one.getBoundingClientRect().right > innerWidth).length"
        )
        assert outside == 0
        await screen.tap("by('button', 'Forget what I said')")
        await screen.until(f"!!by('button', 'Say it') && {SPOKEN} === ''")

        await screen.tap("by('button', 'Say it')")
        await screen.until(f"{SPOKEN}.startsWith('Clean the car')")
        await screen.tap("by('button', 'Write it down')")
        # There is something to send: the button that took the voice now sends it.
        await screen.until("!!by('button', 'Send') && !by('button', 'Say it')")
        kept = await screen.js(SPOKEN)
        assert kept.startswith("Clean the car") and kept in LINE


# Every sound the page is given and whether it plays, for a test that has no ears.
EARS = """
window.heard = [];
const play = HTMLMediaElement.prototype.play;
HTMLMediaElement.prototype.play = function () {
  if (this.src.startsWith('blob:')) { window.heard.push(this.src); window.player = this; }
  return play.call(this);
};
"""


async def test_screen_a_message_is_heard_to_its_end_or_until_it_is_stopped(tmp_path: Path) -> None:
    lines = [f"This is the line number {at} of what was done in the car." for at in range(8)]
    told = "The car is clean. " + " ".join(lines) + "\n\n```\nrm -rf blankets\n```"
    async with staged(tmp_path, speaker=Speaker(SPEAKS)) as stage:
        session = await stage.session(wire.Text(text="Let me look."), wire.Text(text=told))
        screen = stage.screen
        await screen.page.call("Page.enable")
        await screen.page.call("Page.addScriptToEvaluateOnNewDocument", source=EARS)
        await screen.phone(width=320)
        await screen.page.call(
            "Page.navigate", url=str(stage.http.base_url.join(f"/car/{session}"))
        )
        await screen.tap("by('button', 'Listen')")
        await screen.until("heard.length > 1 && !player.paused && player.currentTime > 0")
        await screen.tap("by('button', 'Pause')")
        await screen.until("player.paused && !!by('button', 'Go on')")
        await screen.tap("by('button', 'Go on')")
        await screen.until("!player.paused")

        # The work goes on, and so does the voice, until the person stops it.
        await stage.http.post(
            f"/api/sessions/{session}/commands", json={"type": "prompt", "text": "And the seat?"}
        )
        await screen.until("!!by('p', 'Working')")
        assert await screen.js("!player.paused")
        await screen.tap("by('button', 'Be quiet')")
        await screen.until("player.paused && !by('button', 'Listen')")

        # Only the last message offers it, once the agent is done, and it ends by itself.
        stage.engine.session.queue.put_nowait(wire.Text(text="Short one."))
        stage.engine.session.queue.put_nowait(wire.TurnFinished(outcome="completed"))
        await screen.until("!!by('button', 'Listen')")
        assert await screen.js("document.querySelectorAll('[aria-label=Listen]').length") == 1
        await screen.js("window.heard = []")
        await screen.tap("by('button', 'Listen')")
        await screen.until("heard.length === 1 && !!by('button', 'Listen')")


# A microphone that is silent until the test speaks into it, for so many seconds.
MOUTH = """
let mic, out;
navigator.mediaDevices.getUserMedia = async () => {
  mic = new AudioContext();
  out = mic.createMediaStreamDestination();
  const hush = new ConstantSourceNode(mic, { offset: 0 });
  hush.connect(out);
  hush.start();
  return out.stream;
};
window.speak = (seconds) => {
  const voice = new OscillatorNode(mic);
  voice.connect(out);
  voice.start();
  voice.stop(mic.currentTime + seconds);
};
"""
STATUS = "document.querySelector('section[aria-label^=Call] [role=status]')?.textContent"
MOOD = "document.querySelector('.mascot')?.dataset.mood"
WORKING = "!!document.querySelector('section[aria-label^=Call] li .animate-pulse')"
SAID = "[...document.querySelectorAll('section[aria-label^=Call] li')].map((o) => o.textContent)"


async def test_screen_a_project_is_called_from_a_phone_and_the_call_goes_on_unseen(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path, voice=Transcriber(HEARS), speaker=Speaker(SPEAKS)) as stage:
        screen = stage.screen
        await screen.page.call("Page.enable")
        await screen.page.call("Page.addScriptToEvaluateOnNewDocument", source=MOUTH)
        await screen.phone(width=320)
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.tap("by('button', 'Projects and sessions')")
        await asyncio.sleep(0.4)
        await screen.tap("by('button', 'Call car')")
        # Recorded before anybody called: he is heard before any of what listens is up.
        await screen.until(f"{SAID}[0]?.match(/Wolfe/)")
        await screen.until(f"{STATUS} === 'I am listening.'")
        _, mind = stage.engine.calls[-1]
        # What wakes him is not heard.
        mind.queue.put_nowait(wire.TurnFinished(outcome="completed"))

        async def answer(at: int, text: str) -> None:
            for _ in range(200):
                if len(mind.received) > at:
                    break
                await asyncio.sleep(0.05)
            prompt = mind.received[at]
            assert isinstance(prompt, wire.Prompt) and "Clean the car" in prompt.text
            await screen.until(f"{WORKING} && {MOOD} === 'thinking'")
            mind.queue.put_nowait(wire.Words(text=text))
            mind.queue.put_nowait(wire.TurnFinished(outcome="completed"))

        await screen.js("speak(2)")
        await answer(1, "It is clean.")
        await screen.until(f"{SAID}[2] === 'It is clean.'")
        assert (await screen.js(f"{SAID}[1]")).startswith("Clean the car")

        # The page behind another one is what it is under a locked screen: there, and not drawn.
        await screen.until(f"{STATUS} === 'I am listening.'")
        assert not await screen.js(WORKING)
        assert await screen.js(MOOD) == "listening"
        # His ears follow the voice of the person, and rest when it does.
        level = "+document.querySelector('.mascot').style.getPropertyValue('--level')"
        await screen.js("speak(0.3)")
        await screen.until(f"{level} > 0")
        await screen.until(f"{level} === 0")
        await stage.viewer.visit("about:blank")
        await screen.until("document.visibilityState === 'hidden'")
        await screen.js("speak(2)")
        await answer(2, "It still is.")
        await screen.until(f"{SAID}.at(-1) === 'It still is.' && {STATUS} === 'I am listening.'")

        await screen.page.call("Page.bringToFront")
        await screen.tap("by('button', 'Turn the microphone off')")
        await screen.until(f"{STATUS} === 'Your microphone is off.'")
        await screen.js("speak(1)")
        await asyncio.sleep(1.5)
        assert len(mind.received) == 3

        await screen.tap("by('button', 'Put the call away')")
        await screen.until("!!by('button', 'Show the call')")
        assert await screen.js("document.documentElement.scrollWidth <= innerWidth")
        edge = await screen.js("by('button', 'Hang up').getBoundingClientRect().right")
        assert edge <= 320
        await screen.tap("by('button', 'Hang up')")
        await screen.until("!by('button', 'Hang up')")
        for _ in range(100):
            if (await stage.http.get("/api/working")).json() is False:
                return
            await asyncio.sleep(0.05)
        raise AssertionError("the call never ended")


# The microphones a phone lists, which are the places it sounds at, and each one taken. What the
# page plays is noted as it starts: where it plays, and from which second of it.
ROUTES = """
const taken = [], opened = [], order = [];
window.AudioContext = class extends AudioContext {
  constructor() { super(); order.push('sound'); }
};
const give = navigator.mediaDevices.getUserMedia;
navigator.mediaDevices.enumerateDevices = async () =>
  ['Default', 'Speakerphone', 'Headset earpiece'].map((label) =>
    ({ kind: 'audioinput', label, deviceId: label.toLowerCase() }));
navigator.mediaDevices.getUserMedia = (asked) => {
  taken.push(asked.audio.deviceId?.exact);
  order.push('microphone');
  return give(asked);
};
const start = AudioBufferSourceNode.prototype.start;
AudioBufferSourceNode.prototype.start = function (at, from = 0) {
  opened.push({ context: this.context, from, long: this.buffer.duration });
  return start.call(this, at, from);
};
"""


async def test_screen_a_call_moves_to_the_loudspeaker_in_the_middle_of_a_word(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path, voice=Transcriber(HEARS), speaker=Speaker(SPEAKS)) as stage:
        screen = stage.screen
        await screen.page.call("Page.enable")
        await screen.page.call("Page.addScriptToEvaluateOnNewDocument", source=MOUTH + ROUTES)
        await screen.phone(width=320)
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.tap("by('button', 'Call Mr. Wolf')")
        loud = "by('button', 'Loudspeaker')"
        await screen.until(f"{loud}?.ariaPressed === 'false' && opened.length === 1")
        await screen.tap(loud)
        await screen.until(f"{loud}.ariaPressed === 'true' && opened.length === 2")
        assert await screen.js("taken") == ["headset earpiece", "speakerphone"]
        # The same piece, from where it was, through a sound opened after the microphone.
        assert await screen.js("opened[1].from > 0 && opened[1].from < opened[1].long")
        assert await screen.js("opened[0].context.state") == "closed"
        assert await screen.js("opened[1].context.state") == "running"
        assert await screen.js("document.documentElement.scrollWidth <= innerWidth")
        await screen.until(f"{STATUS} === 'I am listening.'")
        await screen.tap("by('button', 'Hang up')")
        await screen.until("!by('button', 'Hang up')")

        await screen.js("order.length = 0")
        await screen.tap("by('button', 'Call Mr. Wolf')")
        await screen.until(f"{loud}?.ariaPressed === 'true' && opened.length === 3")
        assert await screen.js("taken.at(-1)") == "speakerphone"
        # A phone keeps quiet what was open before the microphone, and may stop what is not.
        assert await screen.js("order[0]") == "microphone"
        await screen.js("opened[2].context.suspend()")
        await screen.until(f"{STATUS} === 'I am listening.'")
        await screen.tap("by('button', 'Hang up')")
        await screen.until("!by('button', 'Hang up')")


@pytest.mark.parametrize("whole", [True, False])
async def test_screen_a_locked_call_minds_no_ear_and_opens_with_a_slide(
    tmp_path: Path, whole: bool
) -> None:
    async with staged(tmp_path, voice=Transcriber(HEARS), speaker=Speaker(SPEAKS)) as stage:
        screen = stage.screen
        await screen.page.call("Page.enable")
        # An iPhone gives no page the whole screen.
        iphone = "" if whole else "delete Element.prototype.requestFullscreen;"
        source = MOUTH + ROUTES + iphone
        await screen.page.call("Page.addScriptToEvaluateOnNewDocument", source=source)
        await screen.phone(width=320)
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.tap("by('button', 'Call Mr. Wolf')")
        await screen.until(f"{STATUS} === 'I am listening.' && !!by('button', 'Loudspeaker')")
        assert await screen.js("document.documentElement.scrollWidth <= innerWidth")
        edge = await screen.js("by('button', 'Hang up').getBoundingClientRect().right")
        assert edge <= 320
        await screen.tap("by('button', 'Lock the screen')")
        knob = "by('button', 'Slide to unlock')"
        await screen.until(f"!!{knob} && !!document.fullscreenElement === {json.dumps(whole)}")

        # All over the glass, there is nothing under the ear but the lock.
        lock = f"{knob}.closest('section')"
        under = "document.elementFromPoint(innerWidth * x, innerHeight * y)"
        ends = "[0.01, 0.25, 0.5, 0.75, 0.99]"
        covered = f"{ends}.every((x) => {ends}.every((y) => {lock}.contains({under})))"
        assert await screen.js(covered)
        assert await screen.js(f"getComputedStyle({lock}).backgroundColor") == "rgb(0, 0, 0)"
        far = await screen.js(f"{knob}.parentElement.clientWidth - {knob}.offsetWidth")
        await screen.tap(knob)
        await screen.slide(knob, across=far / 2)
        await screen.slide(knob, down=-300)
        await screen.until(f"{knob}.style.translate === '0px'")
        # Out of the whole screen by a gesture of an ear, the next touch puts it back.
        await screen.js("document.fullscreenElement && document.exitFullscreen()")
        await screen.until("!document.fullscreenElement")
        await screen.tap(f"{knob}.closest('section').firstElementChild")
        await screen.until(f"!!document.fullscreenElement === {json.dumps(whole)}")

        # The call goes on under it.
        _, mind = stage.engine.calls[-1]
        await screen.js("speak(2)")
        for _ in range(200):
            if len(mind.received) > 1:
                break
            await asyncio.sleep(0.05)
        assert len(mind.received) > 1
        assert await screen.js(f"!!{knob}")

        await screen.slide(knob, across=far + 20)
        await screen.until("!!by('button', 'Hang up') && !document.fullscreenElement")
        # At once: a browser may take the touch after a slide for the end of it.
        await screen.tap("by('button', 'Hang up')")
        await screen.until("!by('button', 'Hang up')")


class Told:
    """The notices of the browser of the person. Its push service is `phone`: what the API sends
    there is handed to what the browser runs with no page open, as its own service would."""

    def __init__(self, stage: Stage, phone: Phone) -> None:
        self.stage, self.phone, self.registration = stage, phone, ""

    async def ready(self) -> None:
        def heard(method: str, params: dict[str, Any]) -> None:
            if method == "ServiceWorker.workerRegistrationUpdated":
                for registration in params["registrations"]:
                    self.registration = registration["registrationId"]

        page = self.stage.screen.page
        page.heard = heard
        await page.call("Page.enable")
        await page.call("ServiceWorker.enable")
        await page.call("Browser.grantPermissions", permissions=["notifications"])
        device = self.phone.device()
        given = {
            "endpoint": device.endpoint,
            "keys": {"p256dh": device.p256dh, "auth": device.auth},
        }
        await page.call(
            "Page.addScriptToEvaluateOnNewDocument",
            source=f"PushManager.prototype.subscribe = async () => "
            f"({{ toJSON: () => ({json.dumps(given)}) }})",
        )

    async def settings(self) -> None:
        """The person opens what they are told, on a phone."""
        screen = self.stage.screen
        await screen.tap("by('header button', 'Projects and sessions')")
        await screen.until("document.querySelector('nav').getBoundingClientRect().left === 0")
        await screen.tap("by('nav button', 'Notices')")

    async def next(self) -> dict[str, Any]:
        """The next notice sent, as the device shows it."""
        notice = await self.phone.next()
        tag = notice.session or notice.kind
        # A browser still writing down what it runs loses what is handed to it. A real service
        # cannot be that quick: signing up for it waits for that. Here it is handed over again.
        for _ in range(20):
            await self.stage.screen.page.call(
                "ServiceWorker.deliverPushMessage",
                origin=str(self.stage.http.base_url).rstrip("/"),
                registrationId=self.registration,
                data=notice.model_dump_json(),
            )
            for _ in range(20):
                shown: dict[str, Any] | None = await self.stage.screen.js(
                    f"{self._shown(tag)}.then(([one]) =>"
                    " one && { title: one.title, body: one.body })"
                )
                if shown:
                    return shown
                await asyncio.sleep(0.05)
        raise AssertionError(f"never shown: {notice}")

    async def count(self, tag: str) -> int:
        return int(await self.stage.screen.js(f"{self._shown(tag)}.then((all) => all.length)"))

    async def press(self, tag: str) -> None:
        targets = await self.stage.viewer._get("/json/list")
        [worker] = [one for one in targets if one["type"] == "service_worker"]
        link = await Cdp.open(worker["webSocketDebuggerUrl"])
        await link.call(
            "Runtime.evaluate",
            expression=f"registration.getNotifications({{ tag: '{tag}' }}).then(([notification]) =>"
            " dispatchEvent(new NotificationEvent('notificationclick', { notification })))",
            awaitPromise=True,
        )
        await link.close()

    @staticmethod
    def _shown(tag: str) -> str:
        return (
            "navigator.serviceWorker.getRegistration()"
            f".then((held) => held.getNotifications({{ tag: '{tag}' }}))"
        )


async def test_screen_a_person_who_left_is_told_and_a_press_on_the_notice_opens_its_session(
    tmp_path: Path,
) -> None:
    phone = Phone()
    async with staged(tmp_path, herald=Herald(Devices(), phone.post)) as stage:
        session = await stage.session(wire.Text(text="Done."))
        screen, told = stage.screen, Told(stage, phone)
        await told.ready()
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await stage.open()
        here = (await stage.viewer.tabs())[0]["id"]
        prompt = {"type": "prompt", "text": "Clean the car."}
        await stage.http.post(f"/api/sessions/{session}/commands", json=prompt)
        # Offered once, while there is something to wait for.
        await screen.press("by('button', 'Tell me')")
        assert (await told.next())["title"] == "You will hear from me"
        await screen.until("!by('[role=status]', 'Shall I tell you')")

        # Read as it is said, it is told nowhere else.
        stage.engine.session.queue.put_nowait(wire.Text(text="Halfway."))
        stage.engine.session.queue.put_nowait(wire.TurnFinished(outcome="completed"))
        await screen.until("!by('p', 'Working')")
        assert await phone.quiet()

        # The person goes to another tab, and leaves the page on the start.
        await screen.press("by('nav button', 'Analytics')")
        away = await stage.viewer.visit("about:blank")
        await screen.until("document.hidden")
        await stage.say(session, wire.Text(text="The **car** is clean."))
        assert await told.next() == {"title": "car · Done", "body": "The car is clean."}
        await told.press(session)
        await screen.until("!!by('section', 'Session in car')")
        assert await screen.js("location.pathname") == f"/car/{session}"

        await stage.viewer.shut(away)
        await stage.viewer.bring(here)
        await screen.until("!document.hidden")
        for _ in range(100):
            if await told.count(session) == 0:
                break
            await asyncio.sleep(0.05)
        assert await told.count(session) == 0


async def test_screen_the_notices_of_a_phone_are_chosen_with_a_finger_and_stay_chosen(
    tmp_path: Path,
) -> None:
    phone = Phone()
    devices = Devices()
    async with staged(tmp_path, herald=Herald(devices, phone.post)) as stage:
        screen, told = stage.screen, Told(stage, phone)
        await told.ready()
        await screen.phone(width=320)
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await told.settings()
        await screen.tap("by('label', 'Tell me on this device')?.querySelector('[role=switch]')")
        assert (await told.next())["title"] == "You will hear from me"
        await screen.tap("by('label', 'A scheduled job is done')")
        chosen = (
            "by('label', 'A scheduled job is done')?.querySelector('[role=switch]').ariaChecked"
        )
        await screen.until(f"{chosen} === 'false'")
        outside = await screen.js(
            "[...document.querySelectorAll('[role=dialog], [role=dialog] *')].filter((one) =>"
            " { const { left, right } = one.getBoundingClientRect();"
            " return left < 0 || right > innerWidth }).length"
        )
        assert outside == 0
        assert not devices.telling("jobs", None) and len(devices.telling("finished", None)) == 1

        await screen.page.call("Page.reload")
        await told.settings()
        await screen.until(f"{chosen} === 'false'")


# A window comes and goes with a movement, and is pressed once it is still, or gone.
STILL = "document.querySelector('[role=dialog]')?.getAnimations().length === 0"
GONE = "!document.querySelector('[role=dialog]')"


async def test_screen_a_project_shared_by_e_mail_is_there_for_whoever_takes_the_invitation(
    tmp_path: Path,
) -> None:
    secret, hers = "lots of cream, lots of sugar", "royale with cheese"
    async with staged(tmp_path, data=tmp_path / "data", password=secret) as stage:
        (tmp_path / "projects" / "house").mkdir()
        screen = stage.screen
        address = str(stage.http.base_url)
        await screen.page.call("Page.navigate", url=address)
        await screen.write("asked('Password')", secret)
        await screen.enter()

        # Nobody comes to a server without knowing whose it is.
        await screen.press("by('nav button', 'Account: Administrator')")
        await screen.until(STILL)
        await screen.write("asked('Name')", "Winston Wolfe")
        await screen.write("asked('E-mail')", "wolf@example.com")
        await screen.press("by('button', 'Save')")
        await screen.until("!!by('[role=status]', 'Saved.')")
        await screen.press("by('button', 'Close')")
        await screen.until(GONE)
        await screen.until("!!by('nav button', 'Account: Winston Wolfe')")

        # What a row does comes out under the pointer.
        await screen.press("by('nav button', 'car')")
        await screen.press("by('button', 'Share car')")
        await screen.until(STILL)
        await screen.write("asked('E-mail of whoever you add')", "mia@example.com")
        await screen.enter()
        link = await screen.until("by('input:read-only', 'Invitation for mia@example.com')?.value")
        assert link.startswith(f"{address.rstrip('/')}/#join=")
        await screen.until("!!by('nav span', 'Shared with mia@example.com')")
        # On a phone the window is whole: nothing of it hangs out of the screen.
        await screen.phone()
        window = "document.querySelector('[role=dialog]')"
        assert await screen.js(f"{window}.scrollWidth - {window}.clientWidth") == 0
        assert await screen.js(f"{window}.getBoundingClientRect().right <= innerWidth")
        await screen.page.call("Emulation.clearDeviceMetricsOverride")
        await screen.page.call("Emulation.setTouchEmulationEnabled", enabled=False)
        # Wide again, the projects slide back in.
        await screen.until("document.querySelector('nav').getAnimations().length === 0")
        await screen.press("by('button', 'Close')")
        await screen.until(GONE)
        await screen.press("by('nav button', 'Log out')")
        # From now on it asks who.
        await screen.until("!!asked('E-mail')")

        # Opened in a page that was already there, as a link from a message may be.
        await screen.js(f"location.assign({json.dumps(link)})")
        await screen.write("asked('Your name')", "Mia Wallace")
        await screen.write("asked('A password of your own')", hers)
        await screen.enter()
        await screen.until("!!by('nav button', 'Account: Mia Wallace')")
        await screen.until("!!by('nav span', 'Shared by Winston Wolfe')")
        assert await screen.js("location.href") == address + ("" if address.endswith("/") else "/")
        assert await screen.js(
            "[!!by('nav button', 'house'), !!by('nav button', 'Rename car')]"
        ) == [
            False,
            False,
        ]

        # Whoever owns it gives it to her, and may leave it to her then.
        await screen.press("by('nav button', 'Log out')")
        await screen.write("asked('E-mail')", "wolf@example.com")
        await screen.write("asked('Password')", secret)
        await screen.enter()
        await screen.press("by('nav button', 'car')")
        await screen.press("by('button', 'Share car')")
        await screen.until(STILL)
        await screen.press("by('button', 'Make Mia Wallace the owner of car')")
        await screen.press("by('[role=alertdialog] button', 'Make them the owner')")
        await screen.until("!!by('nav span', 'Shared by Mia Wallace')")
        await screen.until("!document.querySelector('[role=alertdialog]')")
        await screen.press("by('button', 'Leave the project')")
        await screen.until("!by('nav button', 'car') && !!by('nav button', 'house')")


async def test_screen_the_menu_opened_on_a_phone_while_the_page_loads_stays_open(
    tmp_path: Path,
) -> None:
    late = """
    const ask = window.fetch;
    window.fetch = async (...given) => {
      if (String(given[0]).includes('/sessions')) await new Promise((go) => setTimeout(go, 700));
      return ask(...given);
    };
    """
    async with staged(tmp_path) as stage:
        session = await stage.session(wire.Text(text="The car is clean."))
        screen = stage.screen
        await screen.page.call("Page.enable")
        await screen.page.call("Page.addScriptToEvaluateOnNewDocument", source=late)
        await screen.phone()
        await screen.page.call(
            "Page.navigate", url=str(stage.http.base_url.join(f"/car/{session}"))
        )
        await screen.tap("by('header button', 'Projects and sessions')")
        assert not await screen.js("!!by('p', 'The car is clean.')")
        await screen.until("!!by('p', 'The car is clean.')")
        await screen.until("document.querySelector('nav').getAnimations().length === 0")
        assert await screen.js("document.querySelector('nav').getBoundingClientRect().left") == 0


async def test_screen_the_administrator_sets_the_deployment_with_a_finger_and_it_stays_set(
    tmp_path: Path,
) -> None:
    async with staged(tmp_path, data=tmp_path / "data", speaker=Speaker(SPEAKS)) as stage:
        await stage.session(wire.Text(text="The car is clean."))
        screen = stage.screen
        nav = "document.querySelector('nav').getBoundingClientRect()"

        async def go(row: str) -> None:
            await screen.tap("by('header button', 'Projects and sessions')")
            await screen.until(f"{nav}.left === 0")
            await screen.tap(f"by('nav button', '{row}')")
            await screen.until(f"!document.querySelector('nav') || {nav}.right <= 0")

        async def flip(switch: str) -> None:
            await screen.js(f"{switch}.scrollIntoView({{block: 'center'}})")
            await screen.tap(switch)

        async def limit() -> dict[str, float]:
            settings = (await stage.http.get("/api/settings")).json()
            return dict(settings["limits"]["five_hour"])

        await screen.phone(width=320)
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await go("Fill the basket.")
        await screen.until("!!by('button', 'Listen')")

        await go("Settings")
        hours = "by('[role=group]', 'Every 5 hours')"
        top = f"{hours}?.querySelector('[role=slider][aria-label=Limit]')"
        await screen.until(f"!!{top}")
        await screen.js(f"{top}.scrollIntoView({{block: 'center'}})")
        await screen.slide(top, across=-80)
        await screen.until(f"Number({top}.getAttribute('aria-valuenow')) < 65")
        # Dragged faster than any hand does, the browser drops a tap that comes right after.
        await asyncio.sleep(0.5)
        await flip(f"[...{hours}.querySelectorAll('[role=radio]')].at(-1)")
        await screen.until(f"!!{hours}.querySelector('[aria-label=\"At the start\"]')")
        for _ in range(100):
            if (await limit()).get("head_start"):
                break
            await asyncio.sleep(0.05)
        kept = await limit()
        assert 0.4 < kept["limit"] < 0.65 and kept["head_start"] == 0.2
        outside = """[...document.querySelectorAll('main *')]
          .filter((one) => one.getBoundingClientRect().right > innerWidth).length"""
        assert await screen.js(outside) == 0

        # The voice goes from the chats that are there, with nothing opened again.
        await flip("by('[role=switch]', 'Read aloud')")
        await screen.until("by('[role=switch]', 'Read aloud').ariaChecked === 'false'")
        await go("Fill the basket.")
        await screen.until("!!by('p', 'The car is clean.') && !by('button', 'Listen')")

        await screen.js("(window.before = true)")
        await screen.page.call("Page.reload")
        await screen.until("!window.before && !!by('header button', 'Projects and sessions')")
        await go("Settings")
        await screen.until(f"!!{top}")
        shown = await screen.js(f"Number({top}.getAttribute('aria-valuenow'))")
        assert shown == round(kept["limit"] * 100)

        # Set from another page, it shows on this one.
        aloud = "by('[role=switch]', 'Read aloud')"
        assert await screen.js(f"{aloud}.ariaChecked") == "false"
        await stage.http.patch("/api/settings", json={"speaks": True})
        await screen.until(f"{aloud}.ariaChecked === 'true'")


async def test_screen_a_person_connects_their_github_with_a_finger(
    tmp_path: Path, desk: Path
) -> None:
    async with staged(tmp_path, data=tmp_path / "data") as stage:
        screen = stage.screen
        await screen.phone(width=320)
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        nav = "document.querySelector('nav').getBoundingClientRect()"
        await screen.tap("by('header button', 'Projects and sessions')")
        await screen.until(f"{nav}.left === 0")
        await screen.tap("by('nav button', 'Settings')")
        await screen.until(f"!document.querySelector('nav') || {nav}.right <= 0")
        await screen.tap("by('main button', 'Connect')")
        await screen.until("!!by('main output', 'ABCD-1234')")
        away = "by('main a', 'Open GitHub')"
        assert await screen.js(f"{away}.href") == "https://github.com/login/device"
        outside = """[...document.querySelectorAll('main *')]
          .filter((one) => one.getBoundingClientRect().right > innerWidth).length"""
        assert await screen.js(outside) == 0
        # Typed on another device: the page is not touched.
        (desk / "typed").write_text("yes")
        await screen.until("!!by('main h4', '@mia-w')")
        await screen.tap("by('main button', 'Disconnect')")
        await screen.tap("by('[role=alertdialog] button', 'Disconnect')")
        await screen.until("!!by('main button', 'Connect')")


async def test_screen_the_calls_and_who_answers_them_are_set_with_a_finger(tmp_path: Path) -> None:
    async with staged(
        tmp_path, data=tmp_path / "data", voice=Transcriber(HEARS), speaker=Speaker(SPEAKS)
    ) as stage:
        screen = stage.screen
        await screen.phone(width=320)
        await screen.page.call("Page.navigate", url=str(stage.http.base_url))
        await screen.tap("by('header button', 'Projects and sessions')")
        await screen.until("document.querySelector('nav').getBoundingClientRect().left === 0")
        await screen.tap("by('nav button', 'Settings')")
        effort = (
            "by('main [role=group]', 'Calls')?.querySelector('[role=combobox][aria-label=Effort]')"
        )
        await screen.until(f"!!{effort}")
        await screen.until("document.querySelector('nav')?.getBoundingClientRect().left !== 0")
        await screen.js(f"{effort}.scrollIntoView({{block: 'center'}})")
        await screen.tap(effort)
        await screen.tap("by('[role=option]', 'medium effort')")
        await screen.until(f"{effort}.textContent === 'medium effort'")
        kept = (await stage.http.get("/api/settings")).json()
        assert (kept["call_model"], kept["call_effort"]) == ("haiku", "medium")
        outside = """[...document.querySelectorAll('main *')]
          .filter((one) => one.getBoundingClientRect().right > innerWidth).length"""
        assert await screen.js(outside) == 0

        # What it brings and takes away above it does not move the switch from under the finger.
        switch, telephone = "by('[role=switch]', 'Calls')", "by('header button', 'Call')"
        await screen.js("by('main [role=group]', 'High').scrollIntoView({block: 'start'})")
        # The list that closes takes every touch until it is gone.
        gone = "!document.querySelector('[role=listbox]') && !document.body.style.pointerEvents"
        await screen.until(f"!!{telephone} && {gone}")
        before = await screen.js(f"middle({switch})")
        await screen.tap(switch)
        await screen.until(f"!{telephone} && !{effort}")
        assert await screen.js(f"middle({switch})") == pytest.approx(before, abs=1)
        await screen.tap(switch)
        await screen.until(f"!!{telephone} && !!{effort}")
        assert await screen.js(f"middle({switch})") == pytest.approx(before, abs=1)
