"""Text to speech by a process that is up while somebody listens."""

import sys
from collections.abc import Sequence

from wolf_voice.helper import Helper

READER = (sys.executable, "-m", "wolf_voice.reader")
# Longer than any piece takes to be heard, which is when the next one is asked for.
IDLE = 15.0


class Speaker:
    def __init__(self, command: Sequence[str] = READER, idle: float = IDLE) -> None:
        self._helper = Helper(command, idle)
        self.close = self._helper.close

    async def say(self, text: str, language: str) -> bytes:
        """The text as a WAV file, or nothing when there is nothing in it to say."""
        return await self._helper.ask(language.encode(), text.encode())
