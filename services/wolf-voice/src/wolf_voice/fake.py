"""A process that hears without a model, for the tests of whatever holds a `Transcriber`: a
word of `LINE` for each half second of sound, whatever it holds."""

import sys

from wolf_voice.frames import BYTES_A_SECOND, serve

LINE = "Clean the car, line the back seat with blankets and be out of here before nine."
COMMAND = (sys.executable, "-m", "wolf_voice.fake")


def said(_words: bytes, sound: bytes) -> bytes:
    return " ".join(LINE.split()[: len(sound) * 2 // BYTES_A_SECOND]).encode()


if __name__ == "__main__":
    serve(said, sys.stdin.buffer, sys.stdout.buffer)
