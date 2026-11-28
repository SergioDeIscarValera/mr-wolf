"""What every agent engine offers, whatever runs underneath."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from wolf_contracts.engine import Command, Effort, Event, ModelOption, UsageReported

# `ask`: every tool the settings do not allow waits for the person. `auto`: the engine
# judges each one itself, runs what it finds safe and asks about the rest.
type Permissions = Literal["ask", "auto"]


@dataclass(frozen=True)
class SessionSpec:
    cwd: Path
    resume: str | None = None
    instructions: str = ""
    model: str | None = None
    effort: Effort | None = None
    # Whether the session may drive a web browser, where the engine can.
    browser: bool = False
    permissions: Permissions = "ask"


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
