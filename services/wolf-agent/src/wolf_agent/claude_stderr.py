"""What the CLI writes to stderr, as the reason of its failures."""

from collections import deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from wolf_agent.engine import EngineError


class Stderr(deque[str]):
    """The last lines the CLI wrote to stderr, which is where it says why it stopped."""

    def __init__(self) -> None:
        super().__init__(maxlen=5)

    def reason(self, error: Exception) -> str:
        return "\n".join(line.strip() for line in self if line.strip()) or str(error)

    @asynccontextmanager
    async def explained(self) -> AsyncIterator[None]:
        try:
            yield
        except Exception as error:
            raise EngineError(self.reason(error)) from error
