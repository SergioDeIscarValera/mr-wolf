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
from collections.abc import Awaitable, Callable, Iterator, Sequence
from itertools import count
from pathlib import Path
from typing import Any, Protocol

from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, WebSocketException

from wolf_api.errors import ApiError

log = logging.getLogger(__name__)
# Kept drawing while its window is hidden or the screen locked: nobody sits in front of it.
FLAGS = (
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-backgrounding-occluded-windows",
    "--disable-renderer-backgrounding",
    "--disable-background-timer-throttling",
)
# What a service started before anybody logged in does not know about the screen.
DISPLAY = ("WAYLAND_DISPLAY", "DISPLAY", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS")
STARTS_WITHIN = 30
# Pages with nothing on them: what a start leaves behind, one more each time.
EMPTY = ("about:blank", "chrome://newtab/")


class Running(Protocol):
    """A browser that was started: whether it is still there, and how to make it go."""

    @property
    def returncode(self) -> int | None: ...

    async def wait(self) -> int: ...

    def stop(self) -> None: ...


type Starter = Callable[[Sequence[str], Path, int], Awaitable[Running]]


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


async def start(command: Sequence[str], profile: Path, port: int) -> Running:
    env = os.environ | _screen()
    wayland = ["--ozone-platform=wayland"] if env.get("WAYLAND_DISPLAY") else []
    await asyncio.to_thread(profile.mkdir, mode=0o700, parents=True, exist_ok=True)
    process = await asyncio.create_subprocess_exec(
        *command,
        f"--user-data-dir={profile}",
        f"--remote-debugging-port={port}",
        *wayland,
        *FLAGS,
        "about:blank",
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
        self._opening = asyncio.Lock()
        # Who is looking at it or driving it by hand, and when somebody last needed it.
        self._holders = 0
        self._used = time.monotonic()

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.returncode is None

    async def open(self) -> None:
        """Starts it unless it is up, and returns once it answers."""
        async with self._opening:
            self._used = time.monotonic()
            if self.running:
                return
            with socket.socket() as free:
                free.bind(("127.0.0.1", 0))
                self._port = free.getsockname()[1]
            process = self._process = await self._start(self._command, self._profile, self._port)
            deadline = time.monotonic() + STARTS_WITHIN
            while time.monotonic() < deadline and process.returncode is None:
                with contextlib.suppress(OSError):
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
        """Closes one of its pages. The last one is emptied instead: a browser left with no
        page closes itself."""
        last = len(await self.tabs()) < 2
        page = await self.attach(tab)
        # A page that closes may not stay to say so.
        with contextlib.suppress(Exception):
            closing = page.call("Page.navigate", url=EMPTY[0]) if last else page.call("Page.close")
            await asyncio.wait_for(closing, 3)
        with contextlib.suppress(Exception):
            await page.close()

    async def _tidy(self) -> None:
        """Closes the pages with nothing on them, so they are not there the next time."""
        pages = await self.tabs()
        empty = [page["id"] for page in pages if page["url"] in EMPTY]
        for tab in empty[len(empty) == len(pages) :]:
            await self.shut(tab)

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
        if process is None or process.returncode is not None:
            return
        # Asked first, so it writes down its profile. Then made to, every process of it.
        with contextlib.suppress(Exception):
            await self._tidy()
            version = await self._get("/json/version")
            door = await Cdp.open(version["webSocketDebuggerUrl"])
            with contextlib.suppress(Exception):
                await asyncio.wait_for(door.call("Browser.close"), 3)
            await door.close()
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

    async def _get(self, path: str) -> Any:
        def get() -> Any:
            url = f"http://127.0.0.1:{self._port}{path}"
            with urllib.request.urlopen(url, timeout=3) as reply:
                return json.loads(reply.read())

        return await asyncio.to_thread(get)
