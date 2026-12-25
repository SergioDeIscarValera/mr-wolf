"""Speech to text by a process that is up while somebody speaks, and gone soon after."""

import asyncio
import contextlib
import sys
from asyncio.subprocess import PIPE, Process
from collections.abc import Iterable, Sequence

from wolf_voice.frames import ASKED, HEARD

WORKER = (sys.executable, "-m", "wolf_voice.worker")
IDLE = 60.0


class VoiceError(Exception):
    pass


class Transcriber:
    def __init__(self, command: Sequence[str] = WORKER, idle: float = IDLE) -> None:
        self._command, self._idle = command, idle
        self._worker: Process | None = None
        self._turn = asyncio.Lock()
        self._rest: asyncio.Task[None] | None = None

    def awake(self) -> bool:
        return self._worker is not None and self._worker.returncode is None

    async def hear(self, sound: bytes, words: Iterable[str] = ()) -> str:
        """The text of 16-bit samples at 16 kHz, spelling `words` as they are given."""
        # Whoever asked may leave halfway: the frames are finished, or the next ones break.
        return await asyncio.shield(self._hear(sound, "\n".join(words).encode()))

    async def _hear(self, sound: bytes, words: bytes) -> str:
        async with self._turn:
            if self._rest:
                self._rest.cancel()
            try:
                return await self._ask(sound, words)
            except (OSError, asyncio.IncompleteReadError) as error:
                await self._end()
                raise VoiceError("the process that hears speech ended") from error
            finally:
                self._rest = asyncio.create_task(self._leave())

    async def _ask(self, sound: bytes, words: bytes) -> str:
        if self._worker is None or self._worker.returncode is not None:
            self._worker = await asyncio.create_subprocess_exec(
                *self._command, stdin=PIPE, stdout=PIPE
            )
        source, sink = self._worker.stdout, self._worker.stdin
        assert source and sink
        sink.write(ASKED.pack(len(words), len(sound)) + words + sound)
        await sink.drain()
        (size,) = HEARD.unpack(await source.readexactly(HEARD.size))
        return (await source.readexactly(size)).decode()

    async def _leave(self) -> None:
        await asyncio.sleep(self._idle)
        await self._end()

    async def _end(self) -> None:
        worker, self._worker = self._worker, None
        if worker:
            with contextlib.suppress(ProcessLookupError):
                worker.kill()
            await worker.wait()

    async def close(self) -> None:
        if self._rest:
            self._rest.cancel()
        await self._end()
