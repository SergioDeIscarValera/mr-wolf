"""Speech to text by a process that is up while somebody speaks."""

import sys
from collections.abc import Iterable, Sequence

from wolf_voice.helper import Helper

WORKER = (sys.executable, "-m", "wolf_voice.worker")
IDLE = 60.0


class Transcriber:
    def __init__(self, command: Sequence[str] = WORKER, idle: float = IDLE) -> None:
        self._helper = Helper(command, idle)
        self.close = self._helper.close

    async def hear(self, sound: bytes, words: Iterable[str] = ()) -> str:
        """The text of 16-bit samples at 16 kHz, spelling `words` as they are given."""
        return (await self._helper.ask("\n".join(words).encode(), sound)).decode()
