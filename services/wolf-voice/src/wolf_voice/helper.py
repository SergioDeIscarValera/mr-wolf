"""A process that holds a model: up from the first thing asked until a while after the last."""

import asyncio
import contextlib
from asyncio.subprocess import PIPE, Process
from collections.abc import Sequence

from wolf_voice.frames import ANSWERED, ASKED


class VoiceError(Exception):
    pass


class Helper:
    def __init__(self, command: Sequence[str], idle: float) -> None:
        self._command, self._idle = command, idle
        self._process: Process | None = None
        self._turn = asyncio.Lock()
        self._rest: asyncio.Task[None] | None = None

    def awake(self) -> bool:
        return self._process is not None and self._process.returncode is None

    async def ask(self, first: bytes, second: bytes) -> bytes:
        # Whoever asked may leave halfway: the frames are finished, or the next ones break.
        return await asyncio.shield(self._ask(first, second))

    async def _ask(self, first: bytes, second: bytes) -> bytes:
        async with self._turn:
            if self._rest:
                self._rest.cancel()
            try:
                return await self._exchange(first, second)
            except (OSError, asyncio.IncompleteReadError) as error:
                await self._end()
                raise VoiceError(f"{self._command[-1]} ended before it answered") from error
            finally:
                self._rest = asyncio.create_task(self._leave())

    async def _exchange(self, first: bytes, second: bytes) -> bytes:
        if self._process is None or self._process.returncode is not None:
            self._process = await asyncio.create_subprocess_exec(
                *self._command, stdin=PIPE, stdout=PIPE
            )
        source, sink = self._process.stdout, self._process.stdin
        assert source and sink
        sink.write(ASKED.pack(len(first), len(second)) + first + second)
        await sink.drain()
        (size,) = ANSWERED.unpack(await source.readexactly(ANSWERED.size))
        return await source.readexactly(size)

    async def _leave(self) -> None:
        await asyncio.sleep(self._idle)
        await self._end()

    async def _end(self) -> None:
        process, self._process = self._process, None
        if process:
            with contextlib.suppress(ProcessLookupError):
                process.kill()
            await process.wait()

    async def close(self) -> None:
        if self._rest:
            self._rest.cancel()
        await self._end()
