"""How well it hears and speaks: through the real models, in the processes that run them.

Not part of the gate: it needs the models on this machine (`python -m wolf_voice.model`), and
the first run fetches the recordings that come with it.
"""

import io
import random
import re
import time
import unicodedata
import wave
from array import array
from collections.abc import AsyncIterator
from difflib import SequenceMatcher
from pathlib import Path
from typing import BinaryIO

import pytest
import pytest_asyncio

from wolf_voice.dictation import Dictation
from wolf_voice.frames import BYTES_A_SECOND, RATE
from wolf_voice.listener import Listener
from wolf_voice.model import HEARING, NOTICING, SPEAKING, Model
from wolf_voice.speaker import Speaker
from wolf_voice.spoken import spoken
from wolf_voice.transcriber import Transcriber

pytestmark = [
    pytest.mark.voice,
    pytest.mark.asyncio(loop_scope="module"),
    pytest.mark.skipif(
        not all(model.installed() for model in (HEARING, SPEAKING, NOTICING)),
        reason="the models are not here",
    ),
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


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def speaker() -> AsyncIterator[Speaker]:
    speaker = Speaker()
    yield speaker
    await speaker.close()


def _sound(file: Path | BinaryIO) -> bytes:
    """The recording at the rate the model takes, each sample between the two nearest to it."""
    with wave.open(str(file) if isinstance(file, Path) else file) as recording:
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


REPORT = [
    "He revisado los registros y el fallo está en la conexión con la base de datos.",
    "He publicado la versión v0.23.0 a las 14:35.",
    "La RAM bajó de 154 MB a 88 MB, un 43 %, y tarda 0,3 s.",
    "Si soy brusco con usted es porque el tiempo apremia, caballeros.",
    "Queda una cosa abierta: ¿lo lanzo esta noche o espero a mañana?",
]


@pytest.mark.parametrize(
    ("language", "lines"),
    [("es", REPORT), ("en", ["The deployment is done. I read the 37 logs and nothing is wrong."])],
)
async def test_voice_what_it_says_is_understood(
    voice: Transcriber, speaker: Speaker, language: str, lines: list[str]
) -> None:
    heard = [await voice.hear(_sound(io.BytesIO(await speaker.say(o, language)))) for o in lines]
    said, understood = (" ".join(spoken(one, language) for one in of) for of in (lines, heard))
    assert _right(said, understood) >= 0.93, heard


async def test_voice_the_z_of_spain_is_not_heard_as_an_s(
    voice: Transcriber, speaker: Speaker
) -> None:
    """Each of these is another word when it is said with an s. No two readings are the same:
    of the sixteen, fourteen are kept as a rule, and eight without the spelling of `castilian`."""
    words = ["taza", "caza", "cocer", "ciervo", "cima", "zumo", "pozo", "cocido"] * 2
    said = [await speaker.say(f"He dicho {word}, señor.", "es") for word in words]
    heard = [_words(await voice.hear(_sound(io.BytesIO(one)))) for one in said]
    kept = [word for word, others in zip(words, heard, strict=True) if word in others]
    assert len(kept) >= 11, heard


async def test_voice_it_speaks_well_before_the_listener_catches_up(speaker: Speaker) -> None:
    await speaker.say(REPORT[0], "es")
    started = time.perf_counter()
    sound = _sound(io.BytesIO(await speaker.say(REPORT[0], "es")))
    assert time.perf_counter() - started < len(sound) / BYTES_A_SECOND / 3


async def test_voice_a_few_words_are_always_heard(speaker: Speaker) -> None:
    few = ("Sí.", "No.", "Vale.", "Hecho.", "Muy bien.", "Un momento,", "Lo miro.")
    said = [await speaker.say(words, "es") for words in few * 4]
    assert min(len(_sound(io.BytesIO(one))) for one in said) > BYTES_A_SECOND / 4


async def test_voice_nothing_is_said_where_there_are_no_words(speaker: Speaker) -> None:
    assert await speaker.say("🚀", "es") == b""


async def test_voice_somebody_who_speaks_is_noticed_and_a_noisy_room_is_not(
    recordings: dict[str, bytes],
) -> None:
    speech, hiss = array("h", recordings["es.wav"]), random.Random(1)  # noqa: S311
    room = array("h", [int(hiss.gauss(0, 600)) for _ in range(2 * RATE)])
    track = (room + speech + room).tobytes()
    moment = BYTES_A_SECOND // 20
    listener = Listener()
    noticed = [
        await listener.notices(track[at : at + moment]) for at in range(0, len(track), moment)
    ]
    await listener.close()
    spoken_from, spoken_to = 40, 40 + len(speech) * 2 // moment
    assert not any(noticed[:spoken_from])
    assert noticed.index(True) - spoken_from <= 10
    assert not any(noticed[spoken_to + 10 :])
