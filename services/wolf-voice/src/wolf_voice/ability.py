"""Hearing or speaking, for a deployment that turns it on and off as it runs."""

import asyncio
import logging
import sys
from asyncio.subprocess import PIPE
from collections.abc import Awaitable, Callable
from typing import Literal, Protocol

from wolf_voice.model import Model

log = logging.getLogger(__name__)
FETCH = (sys.executable, "-m", "wolf_voice.model")
MEGABYTE = 1_000_000

type State = Literal["absent", "fetching", "ready", "failed"]


class Tool(Protocol):
    @property
    def close(self) -> Callable[[], Awaitable[None]]: ...


class Ability[T: Tool]:
    """A tool there to use while it is on and its model is on this machine. A model that is not is
    fetched by a process apart: what a download leaves in memory goes with it."""

    def __init__(self, tool: T, model: Model, on: bool = False) -> None:
        self._tool, self.model, self.on = tool, model, on
        # From 0 to 1, how much of the model the last fetch has brought.
        self.fetched = 0.0
        self.changed: Callable[[], None] = lambda: None
        self._failed = False
        self._fetching: asyncio.Task[None] | None = None
        self._turn = asyncio.Lock()

    @property
    def state(self) -> State:
        if self._fetching:
            return "fetching"
        if self.model.installed():
            return "ready"
        return "failed" if self._failed else "absent"

    @property
    def tool(self) -> T | None:
        return self._tool if self.on and self.model.installed() else None

    async def turn(self, on: bool) -> None:
        async with self._turn:
            self.on = on
            if not on:
                await self._stop()
            elif self._fetching is None and not self.model.installed():
                self._fetching = asyncio.create_task(self._fetch())

    async def close(self) -> None:
        await self.turn(False)

    async def _stop(self) -> None:
        if self._fetching:
            self._fetching.cancel()
            await asyncio.wait({self._fetching})
            # Cancelled before its first step, it never came to say so itself.
            self._fetching = None
        await self._tool.close()

    async def _fetch(self) -> None:
        self.fetched, self._failed = 0.0, False
        try:
            self._failed = not await self._brought()
        finally:
            self._fetching = None
            self.changed()

    async def _brought(self) -> bool:
        log.info("fetching %s, %d MB", self.model.name, self.model.megabytes)
        process = await asyncio.create_subprocess_exec(*FETCH, self.model.name, stdout=PIPE)
        assert process.stdout
        try:
            async for here in process.stdout:
                self.fetched = min(1.0, int(here) / (self.model.megabytes * MEGABYTE))
            return await process.wait() == 0
        finally:
            if process.returncode is None:
                process.terminate()
                await process.wait()
