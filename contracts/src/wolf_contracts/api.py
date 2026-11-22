"""What the API serves over HTTP, and the frames of a session stream."""

from typing import Literal

from wolf_contracts.engine import Event, Message, UsageReported

VERSION = 1


class Project(Message):
    name: str


class SessionRequest(Message):
    project: str
    resume: str | None = None


class SessionInfo(Message):
    id: str
    project: str
    state: Literal["idle", "busy", "closed"]


class Frame(Message):
    seq: int
    event: Event


class UsageStatus(Message):
    usage: UsageReported | None
    limits: dict[str, float]


class Problem(Message):
    code: str
    message: str
