"""What the API serves over HTTP, and the frames of a session stream."""

import json
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints
from pydantic.json_schema import GenerateJsonSchema, models_json_schema
from pydantic_core import CoreSchema

from wolf_contracts.engine import (
    COMMAND,
    EVENT,
    Effort,
    Event,
    Job,
    Message,
    ModelOption,
    Prompt,
    QuestionAnswer,
    UsageReported,
)

VERSION = 1


class Project(Message):
    name: str


# A project is a directory: its name is one path segment, never hidden, never a way out.
PROJECT_NAME = r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}$"


class ProjectRequest(Message):
    """The name a new project gets, or the new name of one that exists."""

    name: Annotated[str, StringConstraints(pattern=PROJECT_NAME)]


class SessionRequest(Message):
    """Unset, the model and the effort are the ones the deployment set."""

    project: str
    resume: str | None = None
    model: str | None = None
    effort: Effort | None = None
    # The browser it may drive, by name. Unset: the one of the deployment. Empty: none.
    browser: str | None = None


class SessionChange(Message):
    """What an open session runs on from its next turn. A field left out stays as it is."""

    model: str | None = None
    effort: Effort | None = None
    # A browser by name, or empty for none.
    browser: str | None = None


class SessionInfo(Message):
    id: str
    project: str
    state: Literal["idle", "busy", "closed"]
    model: str | None = None
    effort: Effort | None = None
    # What it is about: the start of its first prompt, until it has one.
    title: str | None = None
    # When it last said or was told something, in seconds since 1970. Sessions list newest first.
    active_at: float = 0
    # The one browser it may drive, by name. Empty: none.
    browser: str = ""
    # The job that opened it, by name, when no person did.
    job: str | None = None
    # Whether it said something nobody has read yet, and whether it waits for an answer.
    unread: bool = False
    waiting: bool = False


class JobChange(Message):
    """What a person changes of a job from the list: whether it is paused, and the model and
    the effort its runs get. A field left out stays as it is."""

    paused: bool | None = None
    model: str | None = None
    effort: Effort | None = None


# What a listener is told has changed. It then reads that list again.
type Changed = Literal["projects", "sessions", "jobs"]


class Change(Message):
    """One message of the stream of changes: which list is no longer what the reader holds."""

    changed: Changed


class Level(Message):
    """A model and an effort under one plain name, for whoever does not want to pick both."""

    name: str
    model: str
    effort: Effort


class Options(Message):
    """What a session can run on, and what it gets when nothing is chosen."""

    models: list[ModelOption]
    model: str | None
    effort: Effort
    levels: list[Level]
    # The browsers a session can be given, by name, and the one it gets unasked. Empty: none.
    browsers: list[str] = Field(default_factory=list)
    browser: str = ""


class Frame(Message):
    """One entry of a session transcript: what the agent emitted, or what the person said back,
    a prompt or the answer to a question."""

    seq: int
    event: Event | Prompt | QuestionAnswer


class UsageStatus(Message):
    """The last reading of the account, and the share of each window sessions may spend.

    `limits` is what may be spent by now; `ceilings`, what it rises to by the reset of the
    window. They are the same for a window that is not paced.
    """

    usage: UsageReported | None
    limits: dict[str, float]
    ceilings: dict[str, float]


class Access(Message):
    """Whether this deployment asks for a login, and whether the caller is logged in."""

    login: bool
    authenticated: bool


class Login(Message):
    password: str


class Problem(Message):
    code: str
    message: str


class _FieldsUntitled(GenerateJsonSchema):
    """A title on every field becomes a type of its own in generated code."""

    def field_title_should_be_set(self, schema: CoreSchema) -> bool:
        return False


def schema() -> dict[str, Any]:
    """Every model a client needs, as the definitions of one JSON Schema."""
    models = (
        Project,
        ProjectRequest,
        SessionRequest,
        SessionChange,
        SessionInfo,
        Job,
        JobChange,
        Change,
        Options,
        Frame,
        UsageStatus,
        Access,
        Login,
        Problem,
    )
    _, served = models_json_schema(
        [(model, "serialization") for model in models], schema_generator=_FieldsUntitled
    )
    event = EVENT.json_schema(schema_generator=_FieldsUntitled)
    command = COMMAND.json_schema(schema_generator=_FieldsUntitled)
    definitions = served["$defs"] | event.pop("$defs") | command.pop("$defs")
    return {
        "$id": f"mr-wolf/api/v{VERSION}",
        "$defs": definitions | {"Event": event, "Command": command},
    }


if __name__ == "__main__":
    print(json.dumps(schema(), indent=2))
