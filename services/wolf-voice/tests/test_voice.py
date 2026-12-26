"""How well it hears: recorded speech through the real model, in the process that runs it.

Not part of the gate: it needs the model on this machine (`python -m wolf_voice.model`), and
the first run fetches the recordings that come with it.
"""

import random
import re
import time
import unicodedata
import wave
from array import array
from collections.abc import AsyncIterator
from difflib import SequenceMatcher
from pathlib import Path

import pytest
import pytest_asyncio

from wolf_voice.dictation import Dictation
from wolf_voice.frames import BYTES_A_SECOND, RATE
from wolf_voice.model import HEARING, Model
from wolf_voice.transcriber import Transcriber

pytestmark = [
    pytest.mark.voice,
    pytest.mark.asyncio(loop_scope="module"),
    pytest.mark.skipif(not HEARING.installed(), reason="the model is not here"),
]
RECORDINGS = Model(
    "recordings",
    f"{HEARING.source}/test_wavs",
    {
        "es.wav": "49fd2cfa4b62db7068143c582b35de9d31ec2733495ece3611105131d21de06c",
        "en.wav": "148b936b43ce7c546a866e64da059f0458aee2d65e617f16e9d94f06e8d99ed6",
    },
)
SPANISH = "No preguntes qué puede hacer tu país por ti, pregunta qué puedes hacer tú por tu país."
ENGLISH = "Ask not what your country can do for you, ask what you can do for your country."


@pytest.fixture(scope="module")
def recordings() -> dict[str, bytes]:
    RECORDINGS.fetch()
    return {name: _sound(RECORDINGS.folder() / name) for name in RECORDINGS.files}


# One process for them all: loading the model takes longer than any of them.
@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def voice() -> AsyncIterator[Transcriber]:
    transcriber = Transcriber()
    yield transcriber
    await transcriber.close()


def _sound(path: Path) -> bytes:
    """The recording at the rate the model takes, each sample between the two nearest to it."""
    with wave.open(str(path)) as recording:
        samples = array("h", recording.readframes(recording.getnframes()))
        step = recording.getframerate() / RATE
    places = (n * step for n in range(int((len(samples) - 1) / step)))
    between = (samples[int(p)] * (1 - p % 1) + samples[int(p) + 1] * (p % 1) for p in places)
    return array("h", map(int, between)).tobytes()


def _words(text: str) -> list[str]:
    plain = unicodedata.normalize("NFD", text.lower())
    return re.findall(r"\w+", "".join(c for c in plain if unicodedata.category(c) != "Mn"))


def _right(said: str, heard: str) -> float:
    """The share of the words said that were heard, in their order."""
    words = _words(said)
    blocks = SequenceMatcher(None, words, _words(heard), autojunk=False).get_matching_blocks()
    return sum(block.size for block in blocks) / len(words)


@pytest.mark.parametrize(("name", "said"), [("es.wav", SPANISH), ("en.wav", ENGLISH)])
async def test_voice_each_language_is_told_by_itself_and_written_with_its_marks(
    voice: Transcriber, recordings: dict[str, bytes], name: str, said: str
) -> None:
    heard = await voice.hear(recordings[name])
    assert _right(said, heard) >= 0.9, heard
    assert heard[0].isupper() and heard[-1] in ".?!"


async def test_voice_a_noisy_room_costs_few_words(
    voice: Transcriber, recordings: dict[str, bytes]
) -> None:
    speech = array("h", recordings["es.wav"])
    level = sum(map(abs, speech)) / len(speech) / 3
    noise = random.Random(1)  # noqa: S311
    noisy = array("h", [max(-32768, min(32767, int(s + noise.gauss(0, level)))) for s in speech])
    heard = await voice.hear(noisy.tobytes())
    assert _right(SPANISH, heard) >= 0.8, heard


async def test_voice_nothing_is_made_up_where_nobody_speaks(voice: Transcriber) -> None:
    assert await voice.hear(b"") == ""
    assert await voice.hear(bytes(8 * BYTES_A_SECOND)) == ""


async def test_voice_a_long_dictation_keeps_its_words_across_the_cuts(
    voice: Transcriber, recordings: dict[str, bytes]
) -> None:
    dictation = Dictation(voice.hear)
    dictation.add(recordings["es.wav"] * 6)
    heard = await dictation.text()
    assert _right(" ".join([SPANISH] * 6), heard) >= 0.9, heard


async def test_voice_the_text_is_there_well_before_it_takes_to_say_it(
    voice: Transcriber, recordings: dict[str, bytes]
) -> None:
    speech = recordings["es.wav"]
    await voice.hear(speech)
    started = time.perf_counter()
    await voice.hear(speech, ["worktree", "año nuevo", "C++"])
    assert time.perf_counter() - started < len(speech) / BYTES_A_SECOND / 4
