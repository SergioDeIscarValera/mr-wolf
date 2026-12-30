"""What every agent engine offers, whatever runs underneath."""

from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from wolf_contracts.engine import (
    Command,
    Effort,
    Event,
    ModelOption,
    Permissions,
    Spend,
    UsageReported,
)

# The variable every process an engine starts for a session carries, set to the session's mark:
# what it leaves running can be found when the session goes.
MARK = "WOLF_SESSION"


@dataclass(frozen=True)
class Browser:
    """A browser a session may drive: the name a person calls it and the id of its device.
    With no device it is any browser that is connected."""

    name: str = ""
    device: str = ""


@dataclass(frozen=True)
class Rewind:
    """A point to take a conversation up from: before one of its prompts, by its id, with the
    files the agent changed since put back or left as they are.

    `earlier` are the conversations it was taken up from before, oldest first: one of them may
    hold the only copy of a file that the conversation it goes back in no longer has.
    """

    prompt: str
    files: bool = False
    earlier: tuple[str, ...] = ()


@dataclass(frozen=True)
class SessionSpec:
    cwd: Path
    resume: str | None = None
    instructions: str = ""
    model: str | None = None
    effort: Effort | None = None
    # The one browser the session may drive, where the engine can. None: it has no browser.
    browser: Browser | None = None
    permissions: Permissions = "ask"
    # Whether the person has a terminal of the machine to run what the agent hands them.
    terminal: bool = False
    # Who signs every commit of the session beside the person, as `Name <email>`. None: nobody.
    coauthor: str | None = None
    # The directory that says who git and the GitHub CLI act for, as `wolf_agent.coauthor` lays it
    # out. What it holds may change while the session is open. None: whoever the machine does.
    acting: Path | None = None
    # What its processes carry in `MARK`. Empty: they carry nothing.
    mark: str = ""
    # Where in `resume` it is taken up, on a branch of its own. None: at its end.
    rewind: Rewind | None = None


class ToolError(Exception):
    """A tool could not do what it was asked. The message is for the agent."""


@dataclass(frozen=True)
class Tool:
    """Something the agent of a call can do: it answers in words, or raises `ToolError`."""

    name: str
    description: str
    run: Callable[[Mapping[str, Any]], Awaitable[str]]
    # What it takes, each by its name with what it is: all text.
    takes: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class CallSpec:
    """An agent somebody talks to aloud: it answers at once, reads and never writes, and does no
    more than its `tools` let it."""

    cwd: Path
    instructions: str
    tools: tuple[Tool, ...] = ()
    # The directories whose files it may read, besides `cwd`.
    reads: tuple[Path, ...] = ()
    model: str | None = None
    effort: Effort | None = None
    mark: str = ""


class EngineError(Exception):
    """The engine could not do what it was asked. The message is for whoever asked."""


class Session(Protocol):
    def events(self) -> AsyncIterator[Event]: ...

    async def send(self, command: Command) -> None: ...

    async def close(self) -> None: ...


# Who had an engine session work at a moment, in seconds since 1970: by its id, a person's id,
# or nothing when it was not noted.
type AskedBy = Callable[[str, float], str]


def unnoted(_session: str, _at: float) -> str:
    return ""


class Engine(Protocol):
    """Each call raises `EngineError` when the engine itself fails."""

    async def open(self, spec: SessionSpec) -> Session: ...

    async def call(self, spec: CallSpec) -> Session:
        """A session that says what it writes as it writes it, in `words`, and asks nothing."""
        ...

    async def usage(self) -> UsageReported | None: ...

    async def models(self) -> list[ModelOption]: ...

    async def spending(self, under: Path, asked_by: AskedBy = unnoted) -> list[Spend]:
        """The tokens its sessions in `under`, or below it, spent by hour, model and person."""
        ...

    async def forget(self, cwd: Path) -> None:
        """Erases all it kept of the sessions that worked in `cwd`, which no longer run."""
        ...
