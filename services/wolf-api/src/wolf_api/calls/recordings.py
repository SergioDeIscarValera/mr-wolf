"""What he says again and again, kept as it sounded: the voice takes most of a second for a piece of
two words, which is what somebody in a call waits for."""

import asyncio
import hashlib
from pathlib import Path

from wolf_contracts.api import Language
from wolf_voice.model import SPEAKING
from wolf_voice.speaker import Speaker

# A piece longer than this, in letters, is seldom said twice.
SHORT = 24
# How many are kept: those not said for longest go.
MOST = 300


def named(language: Language, text: str) -> str:
    """Another line, or another voice to say it, is another recording."""
    return hashlib.sha256(f"{SPEAKING.name} {language} {text}".encode()).hexdigest()[:16]


class Recordings:
    def __init__(self, directory: Path | None = None) -> None:
        """`directory`: where they are kept. With none, nothing is."""
        self.directory = directory
        self._recording = asyncio.Lock()

    async def say(self, text: str, language: Language, speaker: Speaker) -> bytes:
        """The text as a WAV file, said anew when it is long."""
        if len(text) > SHORT:
            return await speaker.say(text, language)
        return await self.sound(text, language, speaker)

    async def sound(self, text: str, language: Language, speaker: Speaker) -> bytes:
        """The text as a WAV file, said anew only the first time."""
        if self.directory is None:
            return await speaker.say(text, language)
        kept = self.directory / f"{named(language, text)}.wav"
        async with self._recording:
            if kept.exists():
                kept.touch()
                return kept.read_bytes()
            said = await speaker.say(text, language)
            if said:
                self.directory.mkdir(parents=True, exist_ok=True)
                fresh = kept.with_suffix(".new")
                fresh.write_bytes(said)
                fresh.replace(kept)
                self._forget()
            return said

    def _forget(self) -> None:
        assert self.directory
        kept = sorted(self.directory.glob("*.wav"), key=lambda one: one.stat().st_mtime)
        for old in kept[:-MOST]:
            old.unlink()
