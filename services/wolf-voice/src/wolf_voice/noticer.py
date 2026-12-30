"""The process that notices a voice: a moment of sound on its input, whether somebody speaks on its
output.

It follows one conversation, for what it heard before weighs on what it hears now. Apart from
`worker`, which is busy for a while each time it hears.
"""

from array import array

import sherpa_onnx

from wolf_voice.frames import RATE, Answer, work
from wolf_voice.model import NOTICING
from wolf_voice.worker import FULL_SCALE

VOICE = b"\1"
# How sure it must be, for how long, in seconds, before a sound is a voice, and for how long before
# it is over: a consonant or a breath is neither.
SURE, STARTED, OVER = 0.5, 0.1, 0.2


def noticer() -> Answer:
    (model,) = NOTICING.files
    noticing = sherpa_onnx.VadModel.create(
        sherpa_onnx.VadModelConfig(
            silero_vad=sherpa_onnx.SileroVadModelConfig(
                model=str(NOTICING.folder() / model),
                threshold=SURE,
                min_speech_duration=STARTED,
                min_silence_duration=OVER,
            ),
            sample_rate=RATE,
            num_threads=1,
        )
    )
    window = noticing.window_size()
    held = array("h")
    speaking = False

    def notice(_: bytes, sound: bytes) -> bytes:
        nonlocal speaking
        held.frombytes(sound)
        while len(held) >= window:
            speaking = noticing.is_speech([sample / FULL_SCALE for sample in held[:window]])
            del held[:window]
        return VOICE if speaking else b""

    return notice


if __name__ == "__main__":
    work(noticer)
