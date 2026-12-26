"""What goes between the API and a process of the voice: each side writes one frame in turn."""

import ctypes
import os
import sys
from collections.abc import Callable
from struct import Struct
from typing import BinaryIO

type Answer = Callable[[bytes, bytes], bytes]

# 16-bit samples of one channel.
RATE = 16_000
SAMPLE = 2
BYTES_A_SECOND = RATE * SAMPLE
# The sizes of the two things asked with, and of what is answered: the bytes follow.
ASKED = Struct("!II")
ANSWERED = Struct("!I")


def serve(answer: Answer, source: BinaryIO, sink: BinaryIO) -> None:
    while asked := source.read(ASKED.size):
        first, second = (source.read(size) for size in ASKED.unpack(asked))
        reply = answer(first, second)
        sink.write(ANSWERED.pack(len(reply)) + reply)
        sink.flush()


def work(load: Callable[[], Answer]) -> None:
    """The whole life of a process that holds a model."""
    # The libraries of the model may print: that goes to the log, never among the frames.
    sink = os.fdopen(os.dup(sys.stdout.fileno()), "wb")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    answer = load()
    # Loading takes twice the memory of the model, and glibc would keep it.
    ctypes.CDLL(None).malloc_trim(0)
    serve(answer, sys.stdin.buffer, sink)
