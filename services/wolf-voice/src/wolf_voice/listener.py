"""Whether somebody speaks now, told by a process that is up for as long as they are listened to."""

import sys
from collections.abc import Sequence

from wolf_voice.helper import Helper

NOTICER = (sys.executable, "-m", "wolf_voice.noticer")
IDLE = 60.0


class Listener:
    """One for each conversation."""

    def __init__(self, command: Sequence[str] = NOTICER, idle: float = IDLE) -> None:
        self._helper = Helper(command, idle)
        self.close = self._helper.close

    async def notices(self, sound: bytes) -> bool:
        """Whether there is a voice at the end of the sound, which follows the one before it."""
        return bool(await self._helper.ask(b"", sound))
