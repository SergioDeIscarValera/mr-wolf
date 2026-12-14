"""Readings of the machine for whoever watches it, taken while somebody does and never else."""

import asyncio
import contextlib
import logging
from collections.abc import Callable, Iterator, Mapping

from wolf_api.machine.reader import Machine
from wolf_contracts.api import MachineReading

log = logging.getLogger(__name__)
EVERY = 1.0
# The first reading needs one before it to tell what the machine does: this long before.
FIRST = 0.25


class Watch:
    """One reading at a time for each watcher: a slow one gets the newest, never a queue. The
    machine is looked over, for its sensors and its disks, when it is first watched."""

    def __init__(
        self,
        machine: Callable[[], Machine],
        roots: Callable[[], Mapping[int, str]],
        every: float = EVERY,
    ) -> None:
        self._make, self._roots, self._every = machine, roots, every
        self._machine: Machine | None = None
        self._watchers: set[asyncio.Queue[MachineReading]] = set()
        self._reading: asyncio.Task[None] | None = None

    @contextlib.contextmanager
    def watch(self) -> Iterator[asyncio.Queue[MachineReading]]:
        watcher: asyncio.Queue[MachineReading] = asyncio.Queue(maxsize=1)
        self._watchers.add(watcher)
        if self._reading is None:
            self._reading = asyncio.create_task(self._read())
        try:
            yield watcher
        finally:
            self._watchers.discard(watcher)
            if not self._watchers and self._reading is not None:
                self._reading.cancel()
                self._reading = None

    async def _take(self) -> MachineReading:
        if self._machine is None:
            self._machine = await asyncio.to_thread(self._make)
        return await asyncio.to_thread(self._machine.read, self._roots())

    async def _read(self) -> None:
        # What the machine did while nobody watched is not what it does now. A failure here
        # fails the first reading again, and is told there.
        with contextlib.suppress(Exception):
            await self._take()
        await asyncio.sleep(FIRST)
        loop = asyncio.get_running_loop()
        while True:
            started = loop.time()
            try:
                reading = await self._take()
            except Exception:
                # A file the kernel wrote in a way not foreseen costs one reading, not the stream.
                log.exception("the machine could not be read")
            else:
                for watcher in self._watchers:
                    if watcher.full():
                        watcher.get_nowait()
                    watcher.put_nowait(reading)
            await asyncio.sleep(max(self._every - (loop.time() - started), 0))
