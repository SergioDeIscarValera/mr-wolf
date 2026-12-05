"""How full the context of an agent is, against the count of tokens the CLI compacts it at."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from wolf_agent.engine import EngineError

log = logging.getLogger(__name__)

# What a reply of the model leaves in its context: all of it is read again by the next one.
FILLING = (
    "input_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
    "output_tokens",
)


def filled(usage: dict[str, Any]) -> int:
    return sum(usage.get(part) or 0 for part in FILLING)


def limit(reply: Mapping[str, Any]) -> int:
    """From the answer of the CLI to `get_context_usage`: where it compacts, or its window."""
    if reply.get("isAutoCompactEnabled") and reply.get("autoCompactThreshold"):
        return int(reply["autoCompactThreshold"])
    return int(reply["maxTokens"])


type Ask = Callable[[str], Awaitable[Mapping[str, Any]]]


class Limits:
    """The limit of each model, asked of the CLI once: it follows from the window of the model,
    and a sub-agent may run on another than its session."""

    def __init__(self, ask: Ask) -> None:
        self._ask = ask
        self._known: dict[str, asyncio.Task[int | None]] = {}

    async def of(self, model: str, near: Ask | None = None) -> int | None:
        """`near` asks a CLI already running: it answers for its own model without starting one."""
        if model not in self._known:
            self._known[model] = asyncio.create_task(self._learn(model, near))
        # Whoever stops waiting does not stop the asking, which others wait for too.
        return await asyncio.shield(self._known[model])

    async def _learn(self, model: str, near: Ask | None) -> int | None:
        if near is not None:
            try:
                reply = await near(model)
            except Exception:  # A CLI started for it can still tell.
                log.info("The running CLI gave no context size for %s", model, exc_info=True)
            else:
                if reply.get("model") == model:
                    return limit(reply)
        try:
            return limit(await self._ask(model))
        except EngineError:
            log.warning("The CLI gave no context size for %s", model, exc_info=True)
            return None
