"""What is said so often that it is kept."""

import asyncio
from pathlib import Path
from typing import Any

import pytest

from wolf_api.calls import recordings
from wolf_api.calls.greetings import offered, recorded
from wolf_api.calls.recordings import Recordings


class Mouth:
    def __init__(self) -> None:
        self.asked: list[str] = []

    async def say(self, text: str, language: str) -> bytes:
        self.asked.append(text)
        return f"{language}: {text}".encode()


async def test_a_greeting_is_recorded_once_and_the_rest_of_its_language_with_it(
    tmp_path: Path,
) -> None:
    mouth: Any = Mouth()
    first, second, *_ = offered("es")
    assert await recorded(first.id, Recordings(tmp_path), mouth) == f"es: {first.text}".encode()
    assert mouth.asked == [one.text for one in offered("es")]
    # Another run of the server finds them there.
    assert await recorded(second.id, Recordings(tmp_path), mouth) == f"es: {second.text}".encode()
    assert len(mouth.asked) == len(offered("es"))


async def test_only_the_short_pieces_said_lately_are_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(recordings, "MOST", 2)
    mouth: Any = Mouth()
    kept = Recordings(tmp_path)
    whole = "I washed the seats, and the windows are next."
    for text in ("One moment,", whole, "I look.", "One moment,", whole, "All quiet.", "I look."):
        assert await kept.say(text, "en", mouth) == f"en: {text}".encode()
        await asyncio.sleep(0.01)
    assert mouth.asked == ["One moment,", whole, "I look.", whole, "All quiet.", "I look."]
