"""Who wants to know that something changed: told when it does, instead of asking again."""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager


class Changes[T]:
    """Listeners, each with a queue of what changed since it last looked."""

    def __init__(self) -> None:
        self._listeners: set[asyncio.Queue[T]] = set()

    def tell(self, what: T) -> None:
        for listener in self._listeners:
            listener.put_nowait(what)

    @contextmanager
    def listen(self) -> Iterator[asyncio.Queue[T]]:
        heard: asyncio.Queue[T] = asyncio.Queue()
        self._listeners.add(heard)
        try:
            yield heard
        finally:
            self._listeners.discard(heard)
