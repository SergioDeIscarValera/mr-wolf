"""The engine contract: what an agent session emits and what it accepts."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

VERSION = 1


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SessionStarted(Message):
    type: Literal["session.started"] = "session.started"
    session_id: str
    engine: str
    model: str


class Text(Message):
    type: Literal["text"] = "text"
    text: str


class ToolCall(Message):
    type: Literal["tool.call"] = "tool.call"
    call_id: str
    tool: str
    input: dict[str, Any]


class ToolResult(Message):
    type: Literal["tool.result"] = "tool.result"
    call_id: str
    output: str
    is_error: bool = False


class PermissionRequest(Message):
    type: Literal["permission.request"] = "permission.request"
    request_id: str
    tool: str
    input: dict[str, Any]


class TurnFinished(Message):
    type: Literal["turn.finished"] = "turn.finished"
    outcome: Literal["completed", "cancelled", "failed"]
    detail: str | None = None


type Event = Annotated[
    SessionStarted | Text | ToolCall | ToolResult | PermissionRequest | TurnFinished,
    Field(discriminator="type"),
]

EVENT: TypeAdapter[Event] = TypeAdapter(Event)
