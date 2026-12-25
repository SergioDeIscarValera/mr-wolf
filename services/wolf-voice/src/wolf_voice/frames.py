"""What goes between the API and the process that hears: each side writes one frame in turn."""

from collections.abc import Callable
from struct import Struct
from typing import BinaryIO

type Hear = Callable[[bytes, list[str]], str]

# 16-bit samples of one channel.
RATE = 16_000
SAMPLE = 2
BYTES_A_SECOND = RATE * SAMPLE
# The bytes of the words to expect, one a line, and of the sound: both follow.
ASKED = Struct("!II")
# The bytes of the text that follows.
HEARD = Struct("!I")


def serve(hear: Hear, source: BinaryIO, sink: BinaryIO) -> None:
    while asked := source.read(ASKED.size):
        words, sound = (source.read(size) for size in ASKED.unpack(asked))
        text = hear(sound, words.decode().splitlines()).encode()
        sink.write(HEARD.pack(len(text)) + text)
        sink.flush()
