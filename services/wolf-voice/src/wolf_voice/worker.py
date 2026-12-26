"""The process that hears: speech on its input, its text on its output, until the input ends.

A process of its own, so the memory of the model goes back whole when it ends, and a fault in
the native code of the model never takes the API with it.
"""

import ctypes
import os
import sys
from array import array
from collections.abc import Iterable

import sherpa_onnx

from wolf_voice.frames import BYTES_A_SECOND, RATE, SAMPLE, Hear, serve
from wolf_voice.model import HEARING, PIECES

# Past four, each thread costs more than it saves.
THREADS = min(4, os.cpu_count() or 1)
# How hard the model is pulled towards the words it is told to expect.
PULL = 3.0
# Shorter than any word, and the model fails on nothing at all.
SHORTEST = BYTES_A_SECOND // 5
FULL_SCALE = 32768


def spellable(words: Iterable[str], letters: frozenset[str]) -> list[str]:
    """One word it has no letters for makes the model ignore all of them."""
    return [word for word in words if word.strip() and letters.issuperset(word.replace(" ", ""))]


def recogniser() -> Hear:
    where = HEARING.folder()
    spelling = where / "bpe.vocab"
    listening = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=str(where / "encoder.int8.onnx"),
        decoder=str(where / "decoder.int8.onnx"),
        joiner=str(where / "joiner.int8.onnx"),
        tokens=str(where / PIECES),
        bpe_vocab=str(spelling),
        modeling_unit="bpe",
        model_type="nemo_transducer",
        decoding_method="modified_beam_search",
        hotwords_score=PULL,
        num_threads=THREADS,
    )
    pieces = (line.split("\t")[0] for line in spelling.read_text().splitlines())
    letters = frozenset(piece for piece in pieces if len(piece) == 1)

    def hear(sound: bytes, words: list[str]) -> str:
        if len(sound) < SHORTEST:
            return ""
        stream = listening.create_stream(hotwords="/".join(spellable(words, letters)))
        samples = array("h", sound[: len(sound) // SAMPLE * SAMPLE])
        stream.accept_waveform(RATE, [sample / FULL_SCALE for sample in samples])
        listening.decode_stream(stream)
        return str(stream.result.text).strip()

    return hear


def main() -> None:
    # The libraries of the model may print: that goes to the log, never among the frames.
    sink = os.fdopen(os.dup(sys.stdout.fileno()), "wb")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    hear = recogniser()
    # Loading takes twice the memory of the model, and glibc would keep it.
    ctypes.CDLL(None).malloc_trim(0)
    serve(hear, sys.stdin.buffer, sink)


if __name__ == "__main__":
    main()
