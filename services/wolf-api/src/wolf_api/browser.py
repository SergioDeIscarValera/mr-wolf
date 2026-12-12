"""The browser of this machine: opened when a session needs it and closed when nobody does.

It runs on a profile of its own with the DevTools protocol on a local port, which is how it
is shown and driven from a chat. That port takes no password: it listens on this machine only
and nothing but the API talks to it.
"""

import asyncio
import contextlib
import json
import logging
import os
import signal
import socket
import time
import urllib.request
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator, Sequence
from itertools import count
from pathlib import Path
from typing import Any, Protocol

from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, WebSocketException

from wolf_api.errors import ApiError

log = logging.getLogger(__name__)
# Kept drawing while its window is hidden or the screen locked: nobody sits in front of it.
# With no page of its own: one is opened when somebody goes somewhere.
FLAGS = (
    "--no-first-run",
    "--no-default-browser-check",
    "--no-startup-window",
    "--disable-backgrounding-occluded-windows",
    "--disable-renderer-backgrounding",
    "--disable-background-timer-throttling",
)
# What a service started before anybody logged in does not know about the screen.
DISPLAY = ("WAYLAND_DISPLAY", "DISPLAY", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS")
STARTS_WITHIN = 30
# Pages with nothing on them, as an earlier start or a restored session leaves them.
EMPTY = ("about:blank", "chrome://newtab/")
# What a browser leaves in its profile: the port it was given, and who holds the profile.
PORT_FILE, LOCK = "DevToolsActivePort", "SingletonLock"
# A browser on the DevTools port says to every page that it is driven, and some sites, the
# one the Claude extension signs in on among them, turn it away for that. While a person signs
# in, it does not say so.
UNDECLARED = "--disable-blink-features=AutomationControlled"
# Where the Claude extension, as its store publishes it, offers to sign in.
SIGN_IN_PAGE = "chrome-extension://fcoeoabgfenejglbffodgkkbkcdhcgfn/options.html"


class Running(Protocol):
    """A browser that was started: whether it is still there, and how to make it go."""

    @property
    def returncode(self) -> int | None: ...

    async def wait(self) -> int: ...

    def stop(self) -> None: ...


type Starter = Callable[[Sequence[str], Path], Awaitable[Running]]


class Cdp:
    """One connection of the DevTools protocol: each call is answered by its id."""

    def __init__(self, link: ClientConnection) -> None:
        self._link, self._ids = link, count(1)
        self._waiting: dict[int, asyncio.Future[dict[str, Any]]] = {}
        self._reading = asyncio.create_task(self._read())

    @classmethod
    async def open(cls, url: str) -> Cdp:
        try:
            return cls(await connect(url, max_size=None))
        except WebSocketException as error:
            # A tab that closed between being listed and being asked for.
            raise ApiError(502, "browser_failed", "The browser left.") from error

    async def call(self, method: str, **params: Any) -> dict[str, Any]:
        number = next(self._ids)
        answer: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        self._waiting[number] = answer
        try:
            await self._link.send(json.dumps({"id": number, "method": method, "params": params}))
        except ConnectionClosed as error:
            del self._waiting[number]
            raise ApiError(502, "browser_failed", "The browser left.") from error
        return await answer

    async def close(self) -> None:
        self._reading.cancel()
        await self._link.close()

    async def _read(self) -> None:
        try:
            async for raw in self._link:
                message = json.loads(raw)
                answer = self._waiting.pop(message.get("id", 0), None)
                if answer is None or answer.done():
                    continue
                if "error" in message:
                    answer.set_exception(ApiError(502, "browser_failed", str(message["error"])))
                else:
                    answer.set_result(message.get("result", {}))
        except ConnectionClosed:
            # Cut without a goodbye, as when the browser is killed: the same as gone.
            pass
        finally:
            # The tab or the browser is gone: nobody is left waiting for an answer.
            for answer in self._waiting.values():
                if not answer.done():
                    answer.set_exception(ApiError(502, "browser_failed", "The browser left."))


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _owner(profile: Path) -> int | None:
    """The process of this machine that holds the profile, if a live one does."""
    try:
        host, _, pid = str((profile / LOCK).readlink()).rpartition("-")
    except OSError:
        return None
    if host != socket.gethostname() or not pid.isdigit() or not _alive(int(pid)):
        return None
    return int(pid)


def _undeclared(pid: int) -> bool:
    """Whether the browser of that process was started not saying it is driven."""
    try:
        return UNDECLARED.encode() in Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except OSError:
        return False


def _port(profile: Path) -> int:
    """The port the browser on the profile listens on, as it wrote it. Zero: none written."""
    try:
        return int((profile / PORT_FILE).read_text().split()[0])
    except OSError, ValueError, IndexError:
        return 0


def _screen() -> dict[str, str]:
    """Where the screen of the person logged in is, as their session manager knows it."""
    try:
        shown = os.popen("systemctl --user show-environment 2>/dev/null").read()  # noqa: S605, S607
    except OSError:
        return {}
    pairs = (line.split("=", 1) for line in shown.splitlines() if "=" in line)
    return {name: value for name, value in pairs if name in DISPLAY}


class _Group:
    """The processes of a browser, which are many: they share a group and go together."""

    def __init__(self, process: asyncio.subprocess.Process) -> None:
        self._process = process

    @property
    def returncode(self) -> int | None:
        return self._process.returncode

    async def wait(self) -> int:
        return await self._process.wait()

    def stop(self) -> None:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(self._process.pid, signal.SIGTERM)


class _Left:
    """A browser an earlier run of the API started and did not close. A browser of a snap
    lives in a group of its own, which outlives the API: it is there while it holds its
    profile."""

    def __init__(self, profile: Path, pid: int) -> None:
        self._profile, self._pid = profile, pid

    @property
    def returncode(self) -> int | None:
        return None if _owner(self._profile) == self._pid else 0

    async def wait(self) -> int:
        # Nothing tells this process when another one ends: it is looked at until it has.
        while self.returncode is None:  # noqa: ASYNC110
            await asyncio.sleep(0.2)
        return 0

    def stop(self) -> None:
        if self.returncode is None:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.kill(self._pid, signal.SIGTERM)


async def start(command: Sequence[str], profile: Path) -> Running:
    env = os.environ | _screen()
    wayland = ["--ozone-platform=wayland"] if env.get("WAYLAND_DISPLAY") else []
    await asyncio.to_thread(profile.mkdir, mode=0o700, parents=True, exist_ok=True)
    process = await asyncio.create_subprocess_exec(
        *command,
        f"--user-data-dir={profile}",
        # A port of its choosing, written down in the profile.
        "--remote-debugging-port=0",
        *wayland,
        *FLAGS,
        env=env,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
        start_new_session=True,
    )
    return _Group(process)


class ManagedBrowser:
    """The one browser the API opens, watches and closes."""

    def __init__(
        self, command: Sequence[str], profile: Path, idle: float = 120, starter: Starter = start
    ) -> None:
        self._command, self._profile, self._idle, self._start = command, profile, idle, starter
        self._process: Running | None = None
        self._port = 0
        # Started for a person to sign in: it does not say it is driven, so no agent drives it.
        self.signing_in = False
        self._opening = asyncio.Lock()
        # Who is looking at it or driving it by hand, and when somebody last needed it.
        self._holders = 0
        self._used = time.monotonic()

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.returncode is None

    async def open(self, keep: bool = False) -> None:
        """Starts it unless it is up, and returns once it answers. One started for a person to
        sign in is started again as it always is, unless asked to `keep` it: an agent drives
        only a browser that says it is driven."""
        async with self._opening:
            self._used = time.monotonic()
            if not self.running:
                if not await self._adopt():
                    await self._launch()
                await self._tidy()
            if self.signing_in and not keep:
                await self.close()
                await self._launch()
                await self._tidy()

    async def sign_in(self) -> str:
        """Starts it again for a person to sign in, on the page where the Claude extension
        does, and says which tab that is."""
        async with self._opening:
            self._used = time.monotonic()
            await self.close()
            self.signing_in = True
            await self._launch()
            await self._tidy()
        log.info("the browser is open for a person to sign in")
        return await self.visit(SIGN_IN_PAGE)

    async def _adopt(self) -> bool:
        """Takes over the browser an earlier run left on the profile. One that holds the
        profile with no port to drive it by is a person's own: a browser started over it
        would only hand it a window, so none is."""
        owner = _owner(self._profile)
        if owner is None:
            return False
        self._port = _port(self._profile)
        try:
            await self._get("/json/version")
        except OSError as error:
            raise ApiError(
                409,
                "browser_busy",
                "The profile of the browser is open in a window of this machine. Close it.",
            ) from error
        self._process = _Left(self._profile, owner)
        self.signing_in = _undeclared(owner)
        log.info("the browser left open on port %s is taken over", self._port)
        return True

    async def _launch(self) -> None:
        # What a browser that was killed wrote is no port of the one about to start.
        with contextlib.suppress(FileNotFoundError):
            (self._profile / PORT_FILE).unlink()
        command = [*self._command, UNDECLARED] if self.signing_in else self._command
        process = self._process = await self._start(command, self._profile)
        deadline = time.monotonic() + STARTS_WITHIN
        while time.monotonic() < deadline and process.returncode is None:
            self._port = _port(self._profile)
            with contextlib.suppress(OSError):
                if self._port:
                    await self._get("/json/version")
                    log.info("the browser is open, on port %s", self._port)
                    return
            await asyncio.sleep(0.3)
        await self.close()
        raise ApiError(502, "browser_failed", "The browser of this machine did not start.")

    async def tabs(self) -> list[dict[str, Any]]:
        """Its pages, the one last brought forward first."""
        targets: list[dict[str, Any]] = await self._get("/json")
        return [target for target in targets if target.get("type") == "page"]

    async def attach(self, tab: str) -> Cdp:
        for target in await self.tabs():
            if target["id"] == tab:
                return await Cdp.open(target["webSocketDebuggerUrl"])
        raise ApiError(404, "tab_not_found", "That tab is not open any more.")

    async def shut(self, tab: str) -> None:
        """Closes one of its pages, the last one too: it stays open with none."""
        page = await self.attach(tab)
        # A page that closes may not stay to say so.
        with contextlib.suppress(Exception):
            await asyncio.wait_for(page.call("Page.close"), 3)
        with contextlib.suppress(Exception):
            await page.close()

    async def visit(self, url: str) -> str:
        """Opens a page on `url`, and says which tab it is."""
        async with self._door() as door:
            return str((await door.call("Target.createTarget", url=url))["targetId"])

    async def _tidy(self) -> None:
        """Closes the pages with nothing on them that it came up with."""
        for page in await self.tabs():
            if page["url"] in EMPTY:
                await self.shut(page["id"])

    @contextlib.contextmanager
    def held(self) -> Iterator[None]:
        """While somebody watches it, it stays open."""
        self._holders += 1
        try:
            yield
        finally:
            self._holders -= 1
            self._used = time.monotonic()

    async def close(self) -> None:
        process, self._process = self._process, None
        self.signing_in = False
        if process is None or process.returncode is not None:
            return
        # Asked first, so it writes down its profile. Then made to, every process of it.
        with contextlib.suppress(Exception):
            async with self._door() as door:
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(door.call("Browser.close"), 3)
            # It heard: it gets a moment to leave by itself.
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(process.wait(), 5)
        process.stop()
        log.info("the browser is closed")

    async def tend(self, wanted: Callable[[], bool], every: float = 10) -> None:
        """Closes it once nobody has needed it for a while: no session at work on it, nobody
        watching."""
        while True:
            await asyncio.sleep(every)
            if wanted() or self._holders:
                self._used = time.monotonic()
            elif self.running and time.monotonic() - self._used >= self._idle:
                await self.close()

    @contextlib.asynccontextmanager
    async def _door(self) -> AsyncIterator[Cdp]:
        """A connection to the browser itself, not to one of its pages."""
        door = await Cdp.open((await self._get("/json/version"))["webSocketDebuggerUrl"])
        try:
            yield door
        finally:
            await door.close()

    async def _get(self, path: str) -> Any:
        def get() -> Any:
            url = f"http://127.0.0.1:{self._port}{path}"
            with urllib.request.urlopen(url, timeout=3) as reply:
                return json.loads(reply.read())

        return await asyncio.to_thread(get)
