"""Processes that hear, speak and notice without a model, for the tests of whatever holds a
`Transcriber`, a `Speaker` or a `Listener`: a word of `LINE` for each half second of sound, a beep
for each word, and a voice in whatever is not silence."""

import io
import sys
import wave

from wolf_voice.frames import BYTES_A_SECOND, RATE, SAMPLE, serve

LINE = "Clean the car, line the back seat with blankets and be out of here before nine."
COMMAND = (sys.executable, "-m", "wolf_voice.fake")
SPEAKS, NOTICES = (*COMMAND, "speak"), (*COMMAND, "notice")
BEEP = b"\x00\x10" * 20 + b"\x00\xf0" * 20
BEEPS_A_WORD = 40


def said(_words: bytes, sound: bytes) -> bytes:
    return " ".join(LINE.split()[: len(sound) * 2 // BYTES_A_SECOND]).encode()


def beeps(_language: bytes, text: bytes) -> bytes:
    file = io.BytesIO()
    with wave.open(file, "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(SAMPLE)
        sound.setframerate(RATE)
        sound.writeframes(BEEP * BEEPS_A_WORD * len(text.split()))
    return file.getvalue()


def notices(_: bytes, sound: bytes) -> bytes:
    return b"\1" if any(sound) else b""


if __name__ == "__main__":
    does = {"speak": beeps, "notice": notices}.get(sys.argv[-1], said)
    serve(does, sys.stdin.buffer, sys.stdout.buffer)
