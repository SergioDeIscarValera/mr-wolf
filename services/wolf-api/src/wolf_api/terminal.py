"""A terminal of this machine for each session: the shell of its user, where a person types
what only they can answer, such as the password `sudo` asks for."""

import asyncio
import contextlib
import fcntl
import logging
import os
import pwd
import shutil
import signal
import struct
import termios
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path

from wolf_agent.coauthor import git_env

log = logging.getLogger(__name__)
# What a viewer who arrives later is shown of what the shell said before: its end.
HISTORY = 256 * 1024
# What may wait for a slow viewer before the shell is made to wait for it too, as on a
# terminal that cannot keep up.
BACKLOG = 1024 * 1024
READ = 64 * 1024
# How long a shell is given to leave on a hangup before it is killed.
HANGUP_WITHIN = 2.0
# The end of a line, then the whole line gone: what a person typed is not run with it.
CLEAR_LINE = b"\x05\x15"


def login_shell() -> tuple[str, ...]:
    """The shell the user logs in with, as a login shell: their own path, aliases and prompt."""
    return (pwd.getpwuid(os.getuid()).pw_shell or "/bin/sh", "-l")


def environment(base: Mapping[str, str]) -> dict[str, str]:
    """What the shell starts with: what the deployment runs with, less its own settings, which
    hold the hash of the password and the key that signs the sessions of the web."""
    kept = {name: value for name, value in base.items() if not name.startswith("WOLF_")}
    return kept | {"TERM": "xterm-256color", "COLORTERM": "truecolor"}


class Viewer:
    """Somebody watching a shell: what was said that they have not been sent yet."""

    def __init__(self, history: bytes, drained: Callable[[], None]) -> None:
        self.pending = bytearray(history)
        self._drained = drained
        self.ready = asyncio.Event()
        self.ended = False
        if history:
            self.ready.set()

    def put(self, data: bytes) -> None:
        self.pending += data
        self.ready.set()

    def end(self) -> None:
        self.ended = True
        self.ready.set()

    def take(self) -> bytes:
        data = bytes(self.pending)
        self.pending.clear()
        self.ready.clear()
        self._drained()
        return data


class Shell:
    """One shell on a terminal of its own, and whoever watches it. Start it with `start`."""

    def __init__(self, process: asyncio.subprocess.Process, master: int) -> None:
        self._process, self._fd = process, master
        self._loop = asyncio.get_running_loop()
        self._history = bytearray()
        self._viewers: set[Viewer] = set()
        self._unwritten = bytearray()
        self._paused = False
        self.ended = asyncio.Event()
        os.set_blocking(master, False)
        self._loop.add_reader(master, self._read)
        self._waiting = asyncio.create_task(self._wait())

    @classmethod
    async def start(cls, program: Sequence[str], cwd: Path, env: Mapping[str, str]) -> Shell:
        """`program` in `cwd`. `setsid --ctty` gives it the terminal as its own, which `sudo`
        needs to ask for a password, and does it without forking this threaded process."""
        master, slave = os.openpty()
        try:
            process = await asyncio.create_subprocess_exec(
                "setsid",
                "--ctty",
                *program,
                stdin=slave,
                stdout=slave,
                stderr=slave,
                cwd=cwd,
                env=environment(env),
            )
        except BaseException:
            os.close(master)
            raise
        finally:
            os.close(slave)
        return cls(process, master)

    @property
    def pid(self) -> int:
        return self._process.pid

    @property
    def alive(self) -> bool:
        return not self.ended.is_set()

    @contextlib.contextmanager
    def watched(self) -> Iterator[Viewer]:
        """A viewer of the shell, starting on what it said last, for as long as this lasts."""
        start = len(self._history) - HISTORY
        history = bytes(self._history)
        if start > 0 and (line := history.find(b"\n", start)) >= 0:
            # From the start of a line: never half a character or half a sequence of colour.
            history = history[line + 1 :]
        viewer = Viewer(history, self._drained)
        if self.ended.is_set():
            viewer.end()
        self._viewers.add(viewer)
        try:
            yield viewer
        finally:
            self._viewers.discard(viewer)
            self._drained()

    def write(self, data: bytes) -> None:
        """What the person types. A terminal takes only so much at once: the rest waits."""
        if not self.alive:
            return
        if not self._unwritten:
            with contextlib.suppress(BlockingIOError):
                data = data[os.write(self._fd, data) :]
        if data:
            self._unwritten += data
            self._loop.add_writer(self._fd, self._flush)

    def leave_at_prompt(self, command: str) -> bool:
        """Writes a command at the prompt, not run: only when no program is open in the shell."""
        if not self.alive or os.tcgetpgrp(self._fd) != self._process.pid:
            return False
        self.write(CLEAR_LINE + command.encode())
        return True

    def resize(self, cols: int, rows: int) -> None:
        if self.alive:
            fcntl.ioctl(self._fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    def _drained(self) -> None:
        """A viewer took what waited for it: the shell may go on, when nobody is behind."""
        if self._paused and self.alive and all(len(v.pending) < BACKLOG for v in self._viewers):
            self._paused = False
            self._loop.add_reader(self._fd, self._read)

    async def close(self) -> None:
        """Hangs up on the shell and everything it started, as closing a terminal does."""
        if self.alive:
            self._signal(signal.SIGHUP)
            try:
                await asyncio.wait_for(asyncio.shield(self.ended.wait()), HANGUP_WITHIN)
            except TimeoutError:
                self._signal(signal.SIGKILL)
        await self._waiting

    def _signal(self, number: int) -> None:
        """To the shell and its group. Only just started, it may not lead a group of its own yet."""
        if self._process.returncode is not None:
            # Already gone and reaped: its number may be somebody else's now.
            return
        for send in (os.kill, os.killpg):
            with contextlib.suppress(ProcessLookupError):
                send(self._process.pid, number)

    def _read(self) -> None:
        try:
            data = os.read(self._fd, READ)
        except BlockingIOError:
            return
        except OSError:
            # EIO: no process holds the terminal any more.
            data = b""
        if not data:
            self._loop.remove_reader(self._fd)
            return
        self._history += data
        if len(self._history) > 2 * HISTORY:
            del self._history[: len(self._history) - HISTORY]
        for viewer in self._viewers:
            viewer.put(data)
        if any(len(viewer.pending) >= BACKLOG for viewer in self._viewers):
            self._paused = True
            self._loop.remove_reader(self._fd)

    def _flush(self) -> None:
        try:
            del self._unwritten[: os.write(self._fd, self._unwritten)]
        except BlockingIOError:
            return
        except OSError:
            self._unwritten.clear()
        if not self._unwritten:
            self._loop.remove_writer(self._fd)

    async def _wait(self) -> None:
        code = await self._process.wait()
        log.info("a terminal shell ended with %s", code)
        # What it said last, before it went, is still to be read.
        if not self._paused:
            self._loop.remove_reader(self._fd)
            with contextlib.suppress(OSError):
                while data := os.read(self._fd, READ):
                    for viewer in self._viewers:
                        viewer.put(data)
        self._loop.remove_reader(self._fd)
        self._loop.remove_writer(self._fd)
        # Whatever it left running loses its terminal with it.
        os.close(self._fd)
        self.ended.set()
        for viewer in self._viewers:
            viewer.end()


class Terminals:
    """The shell of each session, started when it is first watched, kept while nobody watches
    and hung up on when the session closes."""

    def __init__(
        self, env: Mapping[str, str] = os.environ, program: Sequence[str] | None = None
    ) -> None:
        self._env, self._program = env, program
        self._shells: dict[str, Shell] = {}
        self._starting = asyncio.Lock()

    @staticmethod
    def available() -> bool:
        return shutil.which("setsid") is not None

    async def open(self, session_id: str, cwd: Path, acting: Path | None = None) -> Shell:
        """`acting` says who git acts for in it, as in the spec of an agent."""
        async with self._starting:
            shell = self._shells.get(session_id)
            if shell is None or not shell.alive:
                shell = self._shells[session_id] = await Shell.start(
                    self._program or login_shell(),
                    cwd,
                    {**self._env, **git_env(acting=acting)},
                )
            return shell

    def shells(self) -> dict[int, str]:
        """The session of each shell running, by its pid."""
        return {shell.pid: session for session, shell in self._shells.items() if shell.alive}

    async def close(self, session_id: str) -> None:
        if shell := self._shells.pop(session_id, None):
            await shell.close()

    async def close_all(self) -> None:
        for session_id in list(self._shells):
            await self.close(session_id)
