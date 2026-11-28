"""What every agent engine offers, whatever runs underneath."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from wolf_contracts.engine import Command, Effort, Event, ModelOption, UsageReported


@dataclass(frozen=True)
class SessionSpec:
    cwd: Path
    resume: str | None = None
    instructions: str = ""
    model: str | None = None
    effort: Effort | None = None
    # Whether the session may drive a web browser, where the engine can.
    browser: bool = False


class EngineError(Exception):
    """The engine could not do what it was asked. The message is for whoever asked."""


class Session(Protocol):
    def events(self) -> AsyncIterator[Event]: ...

    async def send(self, command: Command) -> None: ...

    async def close(self) -> None: ...


class Engine(Protocol):
    """Each call raises `EngineError` when the engine itself fails."""

    async def open(self, spec: SessionSpec) -> Session: ...

    async def usage(self) -> UsageReported | None: ...

    async def models(self) -> list[ModelOption]: ...
