"""The engine contract: what an agent session emits and what it accepts."""

import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

VERSION = 1
# The person every deployment has: whoever set it up, and anyone at all where there is no login.
ADMIN = "admin"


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
    # The call that set going the sub-agent who says it. None: the agent itself.
    parent: str | None = None


class Words(Message):
    """What the agent says in a call, a few letters at a time, as it writes it."""

    type: Literal["words"] = "words"
    text: str


class ToolCall(Message):
    type: Literal["tool.call"] = "tool.call"
    call_id: str
    tool: str
    input: dict[str, Any]
    # The call that set going the sub-agent who says it. None: the agent itself.
    parent: str | None = None


class Media(Message):
    """An image, a sound, a film or any file that goes with a message.

    An engine hands it over with its bytes in `data`, as base64. Whoever keeps the transcript
    puts the bytes away and leaves an `id` in their place: a transcript never carries them.
    """

    mime: str
    name: str = ""
    size: int = Field(default=0, ge=0)
    data: str | None = None
    id: str | None = None


class ToolResult(Message):
    type: Literal["tool.result"] = "tool.result"
    call_id: str
    output: str
    is_error: bool = False
    media: list[Media] = []
    # The call that set going the sub-agent who says it. None: the agent itself.
    parent: str | None = None


class PermissionRequest(Message):
    type: Literal["permission.request"] = "permission.request"
    request_id: str
    tool: str
    input: dict[str, Any]


class MediaShared(Message):
    """Files the agent hands to the person on purpose, with a word about them."""

    type: Literal["media"] = "media"
    media: list[Media]
    note: str = ""


class CommandSuggested(Message):
    """A command the agent needs the person to run in their own terminal: one that asks for a
    password, `sudo` or anything else only they can answer. One line, never run for them."""

    type: Literal["command.suggested"] = "command.suggested"
    command: str = Field(min_length=1, pattern=r"^[^\r\n]*$")
    note: str = ""


class Peer(Message):
    """Another session an agent can talk to."""

    id: str
    # None: a temporary chat.
    project: str | None
    title: str = ""
    state: str = "idle"


class PeersRequest(Message):
    """The agent asks which other sessions there are. A `peers.answer` with this id follows."""

    type: Literal["peers.request"] = "peers.request"
    request_id: str


class PeerMessage(Message):
    """The agent sends another session a message. Its `peer.reply` says at once whether it
    was delivered; what that session answers comes later, as a `prompt` with a `sender`."""

    type: Literal["peer.message"] = "peer.message"
    request_id: str
    to: str
    text: str


class Choice(Message):
    label: str
    description: str = ""


class Question(Message):
    """Something the agent needs decided: a few choices, one or several of which may be taken."""

    question: str
    header: str = ""
    options: list[Choice] = []
    multiple: bool = False


class QuestionRequest(Message):
    """The agent stops and asks. The turn waits for the `question.answer` with this id."""

    type: Literal["question.request"] = "question.request"
    request_id: str
    questions: list[Question]


class TaskStarted(Message):
    """Work the agent sets going beside its own turn: a sub-agent, or a command left running."""

    type: Literal["task.started"] = "task.started"
    task_id: str
    kind: Literal["agent", "command", "other"]
    description: str
    # The tool call that set it going: the `parent` of all a sub-agent says.
    call_id: str | None = None
    # The kind of sub-agent, as the agent named it.
    agent: str = ""


class TaskProgress(Message):
    """What a task is doing now, and what it has spent so far."""

    type: Literal["task.progress"] = "task.progress"
    task_id: str
    activity: str = ""
    tokens: int = Field(default=0, ge=0)
    tools: int = Field(default=0, ge=0)


class TaskFinished(Message):
    type: Literal["task.finished"] = "task.finished"
    task_id: str
    outcome: Literal["completed", "failed", "stopped"]
    summary: str = ""


class ContextReported(Message):
    """How many tokens fill the context of the agent, or of a sub-agent, against the count at
    which it is compacted: the window of the model when it never is."""

    type: Literal["context"] = "context"
    used: int = Field(ge=0)
    limit: int = Field(gt=0)
    model: str
    # The call that set going the sub-agent who says it. None: the agent itself.
    parent: str | None = None


class TurnFinished(Message):
    type: Literal["turn.finished"] = "turn.finished"
    outcome: Literal["completed", "cancelled", "failed", "refused"]
    detail: str | None = None
    # The prompts that waited behind the work and went with the agent, never taken in, by id.
    dropped: list[str] = []


class PromptTaken(Message):
    """The agent took in a prompt that waited behind its work, and starts on it."""

    type: Literal["prompt.taken"] = "prompt.taken"
    prompt_id: str


type Effort = Literal["low", "medium", "high", "xhigh", "max"]
# `ask`: every tool the settings do not allow waits for the person. `auto`: the engine
# judges each one itself, runs what it finds safe and asks about the rest.
type Permissions = Literal["ask", "auto"]


class ModelOption(Message):
    """A model an engine can run a session on, and the efforts it accepts."""

    id: str
    name: str
    description: str = ""
    efforts: list[Effort] = []


class Job(Message):
    """A prompt that runs by itself: each time it is due, in a new session of its project."""

    id: str
    name: str
    project: str
    prompt: str
    # Five cron fields in the time of the machine, or one moment such as `2026-12-01T09:00`.
    schedule: str
    paused: bool = False
    model: str | None = None
    effort: Effort | None = None
    # When it runs next and when it last ran, in seconds since 1970. No next: never again.
    next_at: float | None = None
    last_at: float | None = None
    # The session its last run opened.
    last_session: str | None = None
    # Who scheduled it, by id: its runs are theirs.
    owner: str = ADMIN


class JobsRequest(Message):
    """The agent asks which jobs there are. A `jobs.answer` with this id follows."""

    type: Literal["jobs.request"] = "jobs.request"
    request_id: str


class JobOrder(Message):
    """The agent schedules a job, changes one or deletes it. A `job.reply` follows.

    To create, `name`, `prompt` and `schedule` are set. To change, `job` is its id and only
    what changes is set.
    """

    type: Literal["job.order"] = "job.order"
    request_id: str
    action: Literal["create", "change", "delete"]
    job: str = ""
    name: str | None = None
    prompt: str | None = None
    schedule: str | None = None
    paused: bool | None = None


class Window(Message):
    used: float = Field(ge=0)
    resets_at: int | None = None


class UsageReported(Message):
    type: Literal["usage"] = "usage"
    windows: dict[str, Window]


class Tokens(Message):
    """Tokens of the model: read fresh, written, and read again from or written to its cache."""

    input: int = Field(ge=0)
    output: int = Field(ge=0)
    cache_read: int = Field(ge=0)
    cache_write: int = Field(ge=0)


class Spend(Message):
    """What a person had the sessions of an engine spend in one directory, on one model, within
    one hour."""

    cwd: str
    # The start of the hour, in seconds since 1970.
    hour: int
    model: str
    replies: int = Field(ge=0)
    tokens: Tokens
    # Who asked for it, by id. Empty: nobody noted it, as before there were people.
    person: str = ""


class Prompt(Message):
    """What the person says, and anything they attach to it."""

    type: Literal["prompt"] = "prompt"
    text: str
    media: list[Media] = []
    # Who says it, when it is not the person: another session or a job, by the name it goes by.
    sender: str = ""
    # Whether that sender is a job that came due, and not a session.
    job: bool = False
    # Whether nobody says it: a restart of the service cut work the agent had left running,
    # which `text` names.
    restart: bool = False
    # The person who says it, by id. Set by whoever knows who is asking, never taken from them.
    author: str = ""
    # Given by the session it is said to: what `prompt.taken` names it by.
    id: str = ""
    # Said while the agent was at work: it waits until the agent takes it in.
    queued: bool = False


class PermissionAnswer(Message):
    type: Literal["permission.answer"] = "permission.answer"
    request_id: str
    allow: bool
    reason: str | None = None


class QuestionAnswer(Message):
    """What the person chose: each question, by its text, with the label taken or own words."""

    type: Literal["question.answer"] = "question.answer"
    request_id: str
    answers: dict[str, str]


class PeersAnswer(Message):
    type: Literal["peers.answer"] = "peers.answer"
    request_id: str
    peers: list[Peer]


class PeerReply(Message):
    """What became of a message to another session: delivered, waiting behind a turn, or,
    with `failed`, why it could not be handed over."""

    type: Literal["peer.reply"] = "peer.reply"
    request_id: str
    text: str
    failed: bool = False


class JobsAnswer(Message):
    type: Literal["jobs.answer"] = "jobs.answer"
    request_id: str
    jobs: list[Job]


class JobReply(Message):
    """What became of an order about a job: what was done, or, with `failed`, why not."""

    type: Literal["job.reply"] = "job.reply"
    request_id: str
    text: str
    failed: bool = False


class Cancel(Message):
    type: Literal["cancel"] = "cancel"
    reason: str | None = None


type Event = Annotated[
    SessionStarted
    | Text
    | Words
    | ToolCall
    | ToolResult
    | PermissionRequest
    | MediaShared
    | CommandSuggested
    | PeersRequest
    | PeerMessage
    | JobsRequest
    | JobOrder
    | QuestionRequest
    | TaskStarted
    | TaskProgress
    | TaskFinished
    | ContextReported
    | PromptTaken
    | TurnFinished
    | UsageReported,
    Field(discriminator="type"),
]
type Command = Annotated[
    Prompt
    | PermissionAnswer
    | QuestionAnswer
    | PeersAnswer
    | PeerReply
    | JobsAnswer
    | JobReply
    | Cancel,
    Field(discriminator="type"),
]

EVENT: TypeAdapter[Event] = TypeAdapter(Event)
COMMAND: TypeAdapter[Command] = TypeAdapter(Command)


def schema() -> dict[str, Any]:
    return {
        "$id": f"mr-wolf/engine/v{VERSION}",
        "event": EVENT.json_schema(),
        "command": COMMAND.json_schema(),
    }


if __name__ == "__main__":
    print(json.dumps(schema(), indent=2))
