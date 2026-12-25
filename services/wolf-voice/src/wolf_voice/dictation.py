"""What somebody says, as text, while they are still saying it."""

from array import array
from collections.abc import Awaitable, Callable, Iterable
from itertools import pairwise

from wolf_voice.frames import BYTES_A_SECOND

# Hearing costs time and memory by its length, so what was said is settled, and not heard again,
# at the first silence after `EARLIEST`. Somebody who draws no breath is cut before `LONGEST`,
# at the quietest moment, which is seldom inside a word.
LONGEST = 10 * BYTES_A_SECOND
EARLIEST = 4 * BYTES_A_SECOND
STEP = BYTES_A_SECOND // 10
# A silence is this many steps under this share of the loudest one.
SILENCE = 5
FAINT = 0.05


def settled(sound: bytes) -> int:
    """How many bytes from the start of the sound may be settled: none, until it can be cut."""
    steps = [
        sum(map(abs, array("h", sound[at : at + STEP])))
        for at in range(0, min(len(sound), LONGEST) - STEP + 1, STEP)
    ]
    faint = max(steps, default=0) * FAINT
    first = EARLIEST // STEP
    for at in range(first, len(steps) - SILENCE + 1):
        if max(steps[at : at + SILENCE]) <= faint:
            return (at + SILENCE // 2) * STEP
    if len(sound) <= LONGEST:
        return 0
    around = [one + other for one, other in pairwise(steps[first:])]
    return (first + around.index(min(around)) + 1) * STEP


def joined(pieces: Iterable[str]) -> str:
    """The model ends every piece as a sentence, also the one that goes on in the next."""
    text = ""
    for piece in filter(None, pieces):
        if piece[0].islower():
            text = text.removesuffix(".")
        text = f"{text} {piece}"
    return text.lstrip()


class Dictation:
    def __init__(self, hear: Callable[[bytes], Awaitable[str]]) -> None:
        self._hear = hear
        self._settled: list[str] = []
        self._open = bytearray()
        self.fresh = False

    def add(self, sound: bytes) -> None:
        self._open += sound
        self.fresh = True

    async def text(self) -> str:
        """All that was said so far. What is still open may read otherwise the next time."""
        self.fresh = False
        while end := settled(bytes(self._open)):
            self._settled.append(await self._hear(bytes(self._open[:end])))
            del self._open[:end]
        return joined([*self._settled, await self._hear(bytes(self._open))])
