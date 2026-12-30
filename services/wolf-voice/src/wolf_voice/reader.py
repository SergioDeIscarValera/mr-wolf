"""The process that speaks: a language and a text on its input, their sound on its output.

A process of its own for the reasons of `worker`, and because all it holds goes with it.
"""

import re
import tempfile
from array import array
from pathlib import Path
from struct import Struct

import sherpa_onnx

from wolf_voice.frames import Answer, work
from wolf_voice.model import SPEAKING
from wolf_voice.spoken import spoken

# Past two, a thread costs the processor more than it saves the listener.
THREADS = 2
# Each step costs a tenth of the whole. With fewer than eight a Spanish z slips into an s.
STEPS = {"en": 5, "es": 8}
SPEED = 1.2
# So few letters are lost when they are hurried: two in three "Sí." made no sound, and one in four
# "One moment,".
SHORT, UNHURRIED = 14, 0.94
# Played this much slower a voice is deeper, so it is asked to speak that much faster.
DEPTH = 0.94
# The model says one z of Spain in five as an s: it keeps to them when they are written in Greek.
LISPED = {"c": "θz", "z": "θθh"}
LISP = re.compile(r"c(?=[eiéí])|z", re.IGNORECASE)
# The voice of Mr. Wolf: the second and third male voices of the model, blended into one of his own.
BLEND = {6: 0.6, 7: 0.4}
# The model speaks low, with half a second of nothing at each end.
GAIN, LOUDEST = 1.7, 0.95
FAINT = 0.01
BEFORE, AFTER = 0.03, 0.25
SHAPES = Struct("<6q")
FLOAT = 4


def blended(voices: bytes) -> bytes:
    """One voice out of the many of a file: each kind of trait is a table with a row a voice."""
    count, *style, _, rows, columns = SHAPES.unpack_from(voices)
    traits, at = array("f"), SHAPES.size
    for size in (style[0] * style[1], rows * columns):
        table = array("f", voices[at : at + count * size * FLOAT])
        traits.extend(
            sum(share * table[voice * size + trait] for voice, share in BLEND.items())
            for trait in range(size)
        )
        at += count * size * FLOAT
    return SHAPES.pack(1, *style, 1, rows, columns) + traits.tobytes()


def castilian(text: str) -> str:
    return LISP.sub(lambda letter: LISPED[letter[0].lower()], text)


def dressed(samples: list[float], rate: int) -> list[float]:
    """The sound at the level of any other, with only the silence of a breath around it."""
    loud = [at for at, sample in enumerate(samples) if abs(sample) > FAINT]
    if not loud:
        return []
    heard = samples[max(0, loud[0] - int(BEFORE * rate)) : loud[-1] + int(AFTER * rate)]
    gain = min(GAIN, LOUDEST / max(map(abs, heard)))
    return [sample * gain for sample in heard]


def speaker() -> Answer:
    where = SPEAKING.folder()
    with tempfile.NamedTemporaryFile() as voice:
        voice.write(blended((where / "voice.bin").read_bytes()))
        voice.flush()
        speaking = sherpa_onnx.OfflineTts(
            sherpa_onnx.OfflineTtsConfig(
                model=sherpa_onnx.OfflineTtsModelConfig(
                    supertonic=sherpa_onnx.OfflineTtsSupertonicModelConfig(
                        duration_predictor=str(where / "duration_predictor.int8.onnx"),
                        text_encoder=str(where / "text_encoder.int8.onnx"),
                        vector_estimator=str(where / "vector_estimator.int8.onnx"),
                        vocoder=str(where / "vocoder.int8.onnx"),
                        tts_json=str(where / "tts.json"),
                        unicode_indexer=str(where / "unicode_indexer.bin"),
                        voice_style=voice.name,
                    ),
                    num_threads=THREADS,
                )
            )
        )

    def say(language: bytes, text: bytes) -> bytes:
        tongue = language.decode()
        words = spoken(text.decode(), tongue)
        if not words:
            return b""
        speed = UNHURRIED if len(words) <= SHORT else SPEED
        if tongue == "es":
            words = castilian(words)
        how = sherpa_onnx.GenerationConfig()
        how.num_steps, how.extra = STEPS[tongue], {"lang": tongue}
        # Once more, unhurried, when nothing came out of it.
        for pace in (speed, UNHURRIED):
            how.speed = pace / DEPTH
            sound = speaking.generate(words, how)
            rate = int(sound.sample_rate * DEPTH)
            if samples := dressed(sound.samples, rate):
                break
        with tempfile.NamedTemporaryFile(suffix=".wav") as file:
            sherpa_onnx.write_wave(file.name, samples, rate)
            return Path(file.name).read_bytes()

    return say


if __name__ == "__main__":
    work(speaker)
