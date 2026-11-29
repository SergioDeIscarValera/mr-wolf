"""Who wants to know that something changed: told when it does, instead of asking again."""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager

from wolf_contracts.api import Changed


class Changes:
    """Listeners, each with a queue of what changed since it last looked."""

    def __init__(self) -> None:
        self._listeners: set[asyncio.Queue[Changed]] = set()

    def tell(self, what: Changed) -> None:
        for listener in self._listeners:
            listener.put_nowait(what)

    @contextmanager
    def listen(self) -> Iterator[asyncio.Queue[Changed]]:
        heard: asyncio.Queue[Changed] = asyncio.Queue()
        self._listeners.add(heard)
        try:
            yield heard
        finally:
            self._listeners.discard(heard)
