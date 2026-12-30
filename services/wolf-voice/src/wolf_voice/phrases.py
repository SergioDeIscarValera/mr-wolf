"""What is still being written, in the pieces it can be said in."""

import re

# The first piece is the one somebody waits for: it ends at the first breath. The ones after it are
# made while it is heard, and sound better whole.
SHORTEST, LONGEST = 8, 160
BREATH = re.compile(r"[.!?…:;,](?=\s)|\n")
STOP = re.compile(r"[.!?…:;](?=\s)|\n")


class Phrases:
    def __init__(self) -> None:
        self._open = ""
        self._first = True

    def add(self, text: str) -> list[str]:
        """The pieces the text completes."""
        self._open += text
        pieces = []
        while cut := self._cut():
            pieces.append(self._open[:cut])
            self._open = self._open[cut:]
            self._first = False
        return [said for piece in pieces if (said := piece.strip())]

    def rest(self) -> list[str]:
        """What is left once no more is written. The next to be written opens again."""
        said, self._open, self._first = self._open.strip(), "", True
        return [said] if said else []

    def _cut(self) -> int:
        long = len(self._open) > LONGEST
        mark = (BREATH if self._first or long else STOP).search(self._open, SHORTEST)
        return mark.end() if mark else 0
