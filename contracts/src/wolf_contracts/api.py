"""What the API serves over HTTP, and the frames of a session stream."""

import json
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints, TypeAdapter
from pydantic.json_schema import GenerateJsonSchema, models_json_schema
from pydantic_core import CoreSchema

from wolf_contracts.engine import (
    ADMIN,
    COMMAND,
    EVENT,
    Effort,
    Event,
    Job,
    Media,
    Message,
    ModelOption,
    Permissions,
    Prompt,
    QuestionAnswer,
    Tokens,
    UsageReported,
)

VERSION = 1


class Project(Message):
    name: str
    # Put away as concluded: kept whole, listed apart from the projects at work.
    archived: bool = False
    # Whose it is, and who else it is shared with, by id.
    owner: str = ADMIN
    members: list[str] = Field(default_factory=list)


# A project is a directory: its name is one path segment, never hidden, never a way out.
PROJECT_NAME = r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}$"


class ProjectRequest(Message):
    """The name a new project gets, or the new name of one that exists."""

    name: Annotated[str, StringConstraints(pattern=PROJECT_NAME)]


class ProjectChange(Message):
    """The new name of a project, and whether it is archived. A field left out stays as it is."""

    name: Annotated[str, StringConstraints(pattern=PROJECT_NAME)] | None = None
    archived: bool | None = None


class SessionRequest(Message):
    """Unset, the model and the effort are the ones the deployment set."""

    # None: a temporary chat, in an empty directory of its own, erased with it when it closes.
    project: str | None
    resume: str | None = None
    model: str | None = None
    effort: Effort | None = None
    # The browser it may drive, by name. Unset: the one of the deployment. Empty: none.
    browser: str | None = None


# What a person calls a session: one line, short enough for a row of a list.
type SessionName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
]


class SessionChange(Message):
    """What an open session runs on from its next turn, and what it is called from now on.
    A field left out stays as it is."""

    model: str | None = None
    effort: Effort | None = None
    # A browser by name, or empty for none.
    browser: str | None = None
    title: SessionName | None = None
    archived: bool | None = None


class SessionInfo(Message):
    id: str
    # None: a temporary chat.
    project: str | None
    state: Literal["idle", "busy", "closed"]
    model: str | None = None
    effort: Effort | None = None
    # The name a person gave it. Until then, the start of its first prompt, once it has one.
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
    # Whether something it left running, a sub-agent or a command, goes on with its turn over.
    background: bool = False
    # Put away as concluded: it holds no engine and is listed apart.
    archived: bool = False
    # Who opened it, by id. A temporary chat is theirs alone.
    owner: str = ADMIN


type SaidKind = Literal["prompt", "answer", "question", "failure"]


class LastSaid(Message):
    """The start of the last thing said in a session, by either side, with no Markdown."""

    session: str
    kind: SaidKind
    text: str


class JobChange(Message):
    """What a person changes of a job from the list: whether it is paused, and the model and
    the effort its runs get. A field left out stays as it is."""

    paused: bool | None = None
    model: str | None = None
    effort: Effort | None = None


# What a listener is told has changed. It then reads that list again.
type Changed = Literal["projects", "sessions", "jobs", "browser", "people", "settings"]


class Change(Message):
    """One message of the stream of changes: which list is no longer what the reader holds."""

    changed: Changed


class BrowserTab(Message):
    id: str
    title: str = ""
    url: str = ""
    loading: bool = False


class BrowserDialog(Message):
    """What a page asks with a window of its own, and stands still until it is answered: to
    read something, to say yes or no, to write something, or whether to leave it."""

    kind: Literal["alert", "confirm", "prompt", "beforeunload"]
    message: str = ""
    # What a `prompt` comes with written already.
    text: str = ""


class BrowserState(Message):
    """What a viewer of the browser is told beside its picture, which comes as bytes."""

    type: Literal["state"] = "state"
    tabs: list[BrowserTab]
    # The tab that is shown.
    tab: str
    # Whether the viewer may drive it now: not while a session is at work on it.
    control: bool
    # What the page of that tab asks, while it does. There is no picture of it meanwhile.
    dialog: BrowserDialog | None = None


class BrowserClipboard(Message):
    """What a viewer copied or cut on the page, for the clipboard of their own machine."""

    type: Literal["clipboard"] = "clipboard"
    text: str


class ListOption(Message):
    label: str
    group: str = ""
    disabled: bool = False


class BrowserList(Message):
    """The list the viewer pressed on the page, for them to pick from: its browser would open
    it in a window that is in no picture. Where it is goes from 0 to 1 across the picture."""

    type: Literal["list"] = "list"
    options: list[ListOption]
    # The place of the one it has now, -1 for none.
    chosen: int
    x: float
    y: float
    width: float
    height: float


class BrowserCursor(Message):
    """The shape of the pointer where the viewer has it on the page, by its name in CSS."""

    type: Literal["cursor"] = "cursor"
    shape: str


class BrowserStatus(Message):
    """Whether the Claude extension of the browser of this machine is signed in, which an agent
    needs to drive it. Unknown until that browser was opened once."""

    signed_in: bool | None = None
    # Whether it runs as for a person signing in: not saying it is driven, until an agent is.
    signing_in: bool = False


class ShowTab(Message):
    type: Literal["tab"] = "tab"
    id: str


class OpenTab(Message):
    """Opens an empty tab and shows it."""

    type: Literal["open"] = "open"


class CloseTab(Message):
    type: Literal["close"] = "close"
    id: str


class Room(Message):
    """The room the viewer has for the picture, in the pixels of their page, each of them
    `density` dots of their screen: no bigger picture is sent. With `fit`, the page takes the
    size of the room while the viewer may drive it, so it is read at its own size."""

    type: Literal["room"] = "room"
    width: int = Field(ge=1, le=8192)
    height: int = Field(ge=1, le=8192)
    density: float = Field(default=1, ge=0.5, le=4)
    fit: bool = False


class Look(Message):
    """Whether somebody looks at the picture of the browser, or at a session: not while their
    tab is hidden, their phone locked or, under a mouse, nobody there to move it."""

    type: Literal["look"] = "look"
    on: bool
    # On looking away, for how many seconds they had given no sign of being there.
    idle: float = Field(default=0, ge=0)


class Seen(Message):
    """The viewer drew the picture it was sent: the next one may come. One at a time, so a
    slow link shows the page as it is now, not a queue of how it was."""

    type: Literal["seen"] = "seen"


class Pointer(Message):
    """The pointer over the picture. `x` and `y` go from 0 to 1 across it. `button` is the one
    pressed or let go, or the one held while it moves: a page drags with nothing less."""

    type: Literal["pointer"] = "pointer"
    kind: Literal["move", "down", "up"]
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    button: Literal["none", "left", "middle", "right"] = "none"
    clicks: int = 0
    # As in a `Key`.
    modifiers: int = 0


class Wheel(Message):
    type: Literal["wheel"] = "wheel"
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    dx: float = 0
    dy: float = 0


class Key(Message):
    """A key as the keyboard of the viewer names it. `text` is what it types, if anything."""

    type: Literal["key"] = "key"
    kind: Literal["down", "up"]
    key: str
    code: str = ""
    key_code: int = 0
    text: str = ""
    # Alt 1, Control 2, Meta 4, Shift 8, added up.
    modifiers: int = 0
    # What the key does to the page as the system of the viewer means it, Command+C on a Mac
    # as Control+C elsewhere. A copy or a cut answers with a `BrowserClipboard`.
    commands: list[Literal["selectAll", "undo", "redo", "cut", "copy"]] = Field(
        default_factory=list
    )


class TypeText(Message):
    """Text put in whole: what is pasted, or written by a keyboard that sends no keys."""

    type: Literal["text"] = "text"
    text: str


class Go(Message):
    """Where the tab shown goes: an address, words to search for, or back, forward or again
    along its history; or no further, when it is told to `stop` loading."""

    type: Literal["go"] = "go"
    url: str = ""
    to: Literal["address", "back", "forward", "reload", "stop"] = "address"


class Answer(Message):
    """The answer to what the page asks in its `BrowserDialog`. `text` is for a `prompt`."""

    type: Literal["answer"] = "answer"
    accept: bool
    text: str = ""


class Pick(Message):
    """The option picked from the `BrowserList` the viewer was sent last, by its place."""

    type: Literal["pick"] = "pick"
    option: int = Field(ge=0)


class SignIn(Message):
    """Opens the browser again as for a person, and on where the Claude extension signs in. A
    site that turns away a browser that says it is driven lets the person through."""

    type: Literal["sign_in"] = "sign_in"


type BrowserInput = Annotated[
    ShowTab
    | OpenTab
    | CloseTab
    | Room
    | Look
    | Seen
    | Pointer
    | Wheel
    | Key
    | TypeText
    | Go
    | Answer
    | Pick
    | SignIn,
    Field(discriminator="type"),
]


class Level(Message):
    """A model and an effort under one plain name, for whoever does not want to pick both."""

    name: Literal["Low", "Medium", "High"]
    model: Annotated[str, Field(min_length=1)]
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
    # Whether that browser is opened by this machine, and so can be watched and driven.
    watchable: bool = False
    # Whether a session has a terminal on this machine for the person to type in.
    terminal: bool = False
    # Whether this machine turns what the person says into text.
    voice: bool = False
    # Whether this machine says aloud what the agent writes.
    speech: bool = False
    # Whether a project, or Mr. Wolf himself, can be called.
    calls: bool = False


class Rewound(Message):
    """The conversation went back to before one of its prompts. What was said from that prompt
    on is kept as a version the person can come back to."""

    type: Literal["rewound"] = "rewound"
    prompt_id: str
    # The engine session that holds the version left: what to resume to come back to it.
    left: str | None = None
    # The prompt that starts the version brought back in its place, and the engine session of it.
    restored: str | None = None
    resumes: str | None = None
    # Whether the files the agent changed went back too.
    files: bool = False


class RewindRequest(Message):
    """Says a prompt again, edited or as it was, from the point of the conversation it was said."""

    prompt_id: str
    text: str
    media: list[Media] = Field(default_factory=list)
    # Whether the files the agent changed since that prompt go back too.
    files: bool = False


class VersionRequest(Message):
    """Brings back the version of the conversation that starts with one prompt, in place of the
    version shown, which starts with another."""

    prompt_id: str
    instead: str


class Frame(Message):
    """One entry of a session transcript: what the agent emitted, what the person said back, a
    prompt or the answer to a question, or the conversation going back to an earlier point."""

    seq: int
    event: Event | Prompt | QuestionAnswer | Rewound
    # When it was taken in, in seconds since 1970. None in a transcript kept before frames had it.
    at: float | None = None
    # Whether the long texts of its tool call or result were cut, in a stream asked to be brief:
    # the whole of it is read by its `seq`. Said only when they were.
    cut: bool = Field(default=False, exclude_if=lambda cut: not cut)


# What a device may be told of: a session that waits for its person, one that ended its turn, a
# scheduled job that ended its own, and the machine in need of a hand.
type Topic = Literal["waiting", "finished", "jobs", "machine"]


class PushKey(Message):
    """The public key of this deployment, which a browser asks for to let it push."""

    key: str


class Device(Message):
    """A browser that takes notices with its page closed: where they are pushed, the keys only
    it can read them with, and what it wants to be told."""

    endpoint: str = Field(pattern=r"^https://")
    p256dh: str
    auth: str
    topics: list[Topic]
    # Of the sessions people write to, only those written to from this device.
    mine: bool = False


class Notice(Message):
    """What a device is told. Its screen puts it in the language of whoever reads it."""

    kind: Literal["hello", "question", "permission", "finished", "failed", "disk"]
    # What was asked, said last or went wrong, in short.
    text: str = ""
    session: str | None = None
    project: str | None = None
    title: str | None = None


class UsageStatus(Message):
    """The last reading of the account, and the share of each window sessions may spend.

    `limits` is what may be spent by now; `ceilings`, what it rises to by the reset of the
    window. They are the same for a window that is not paced.
    """

    usage: UsageReported | None
    limits: dict[str, float]
    ceilings: dict[str, float]


type Allowance = Annotated[float, Field(gt=0, le=1)]


class WindowLimit(Message):
    """The share of a usage window sessions may spend. With a head start it is earned evenly as
    the window goes by, that part of it being there from its first moment."""

    limit: Allowance
    head_start: Allowance | None = None


class SettingsChange(Message):
    """What the administrator sets of the deployment while it runs. A field left out, or a window,
    stays as it is."""

    limits: dict[str, WindowLimit] | None = None
    hears: bool | None = None
    speaks: bool | None = None
    # Empty: the one of the login.
    model: str | None = None
    effort: Effort | None = None
    # What stands behind the name of each. One left out goes back to what it started with.
    levels: list[Level] | None = None
    # Whether the calls are wanted, where it both hears and speaks, and who answers them.
    calls: bool | None = None
    call_model: Annotated[str, Field(min_length=1)] | None = None
    call_effort: Effort | None = None
    permissions: Permissions | None = None
    coauthor: bool | None = None
    terminal: bool | None = None
    browser: str | None = None
    # How long, in seconds, a session sits untouched before its engine is let go.
    idle_seconds: Annotated[float, Field(ge=10, le=86400)] | None = None


class SpeechAbility(Message):
    """Hearing or speaking: whether it is wanted, and how its model on this machine is."""

    on: bool
    state: Literal["absent", "fetching", "ready", "failed"]
    megabytes: int
    # From 0 to 1, while it is fetched.
    fetched: float


class DeploymentSettings(Message):
    """What a `SettingsChange` changes, as it stands."""

    limits: dict[str, WindowLimit]
    hears: SpeechAbility
    speaks: SpeechAbility
    model: str
    effort: Effort
    levels: list[Level]
    calls: bool
    call_model: str
    call_effort: Effort
    permissions: Permissions
    coauthor: bool
    terminal: bool
    browser: str
    idle_seconds: float
    # Whether any of it was set here, over what the deployment starts with.
    changed: bool


class TokenSpend(Message):
    """What a person spent in a project on one model within one hour."""

    # The start of the hour, in seconds since 1970, as every `hour` of these tables.
    hour: int
    # Empty: projects the reader does not reach, told only by who spent it.
    project: str
    model: str
    replies: int = Field(ge=0)
    tokens: Tokens
    # Who asked for it, by id.
    person: str = ADMIN


class ToolUse(Message):
    hour: int
    project: str
    tool: str
    calls: int = Field(ge=0)
    errors: int = Field(ge=0)


class FileTouch(Message):
    """Files an agent wrote whole or edited in place, by their extension. Empty: none."""

    hour: int
    project: str
    extension: str
    written: int = Field(ge=0)
    edited: int = Field(ge=0)


class CommitTally(Message):
    """Commits of a project within one hour: Mr. Wolf's own, or a person's alone."""

    hour: int
    project: str
    wolf: bool
    commits: int = Field(ge=0)
    added: int = Field(ge=0)
    removed: int = Field(ge=0)


class TurnRecord(Message):
    """One turn: when it was asked for, how long it ran, how it ended and who asked."""

    session: str
    project: str
    model: str
    at: float
    seconds: float = Field(ge=0)
    outcome: Literal["completed", "cancelled", "failed", "refused"]
    tools: int = Field(ge=0)
    sender: Literal["person", "job", "session", "restart"]
    # The person behind it, by id. Empty: nobody noted it, as before there were people.
    person: str = ""


class SessionRecord(Message):
    """A session as it was, kept after it is closed."""

    id: str
    project: str
    title: str = ""
    job: bool = False


class PullRecord(Message):
    """A pull request an agent opened."""

    session: str
    project: str
    at: float
    url: str


class Analytics(Message):
    """What the agents of this deployment did, and what it cost, as tables a reader slices."""

    generated_at: float
    sessions: list[SessionRecord]
    turns: list[TurnRecord]
    tokens: list[TokenSpend]
    tools: list[ToolUse]
    files: list[FileTouch]
    commits: list[CommitTally]
    pulls: list[PullRecord]


# CPU is counted in cores: 1.0 keeps one core busy the whole time, as `top` counts it.
type Cores = Annotated[float, Field(ge=0)]
type Share = Annotated[float, Field(ge=0, le=1)]
type Bytes = Annotated[int, Field(ge=0)]


class ProcessLoad(Message):
    """One process as it runs now."""

    pid: int
    name: str
    # How it was started, shortened.
    command: str
    user: str
    cpu: Cores
    # Resident, in bytes.
    memory: Bytes
    # The share of a GPU its work took. None: it holds no GPU, or the machine cannot tell.
    gpu: Share | None = None
    # The session that started it, by id. None: no session did.
    session: str | None = None
    # Whether it is the deployment itself, or what it runs for every session.
    wolf: bool = False


class SessionLoad(Message):
    """What every process a session started takes, together."""

    session: str
    processes: int = Field(ge=1)
    cpu: Cores
    memory: Bytes
    gpu: Share | None = None
    # Its busiest process, by name: what a person recognizes.
    busiest: str
    # Whose session it is, by id. None: it is closed.
    owner: str | None = None


class CpuReading(Message):
    model: str
    # The share of all cores at work, and of each one.
    used: Share
    cores: list[Share]
    # How many processes waited for a core, on average over 1, 5 and 15 minutes.
    load: list[float] = Field(min_length=3, max_length=3)
    # Celsius. None: the machine has no sensor it can read.
    temperature: float | None = None


class MemoryReading(Message):
    total: Bytes
    # What could be handed out now without anything going to swap.
    available: Bytes
    # Files kept in memory, given back when asked for.
    cached: Bytes
    swap_total: Bytes
    swap_used: Bytes


class GroupReading(Message):
    """The control group the deployment runs in, with everything its sessions started there:
    past its limit, the kernel ends one of them."""

    # What it holds and cannot give back: the files it read do not count.
    memory: Bytes
    limit: Bytes | None = None
    # The share of the limit at which every idle engine is let go.
    release_at: Share
    cpu: Cores
    # Processes the kernel ended for want of memory, since the deployment started.
    oom_kills: int = Field(ge=0)


class GpuReading(Message):
    name: str
    busy: Share | None = None
    # Its own memory, and the memory of the machine it borrows: an integrated GPU lives on that.
    memory_used: Bytes | None = None
    memory_total: Bytes | None = None
    shared_used: Bytes | None = None
    shared_total: Bytes | None = None
    temperature: float | None = None
    # Watts.
    power: float | None = None


# What the deployment keeps on a file system: the projects, its own data, temporary files.
type DiskRole = Literal["projects", "data", "temporary"]


class DiskReading(Message):
    """A file system that holds something of the deployment, as `roles` says."""

    path: str
    total: Bytes
    used: Bytes
    roles: list[DiskRole]


class Traffic(Message):
    """Bytes a second, over the last reading."""

    received: float = Field(ge=0)
    sent: float = Field(ge=0)
    read: float = Field(ge=0)
    written: float = Field(ge=0)


class Pressure(Message):
    """The share of the last ten seconds in which some process waited for a core, for memory
    or for a disk: how much the machine holds its work back."""

    cpu: Share
    memory: Share
    io: Share


class MachineReading(Message):
    """The machine the deployment runs on, as it is now: one reading of a stream."""

    at: float
    uptime: float
    cpu: CpuReading
    memory: MemoryReading
    group: GroupReading | None = None
    pressure: Pressure | None = None
    gpus: list[GpuReading]
    disks: list[DiskReading]
    traffic: Traffic
    # How many processes run, and the busiest of them by CPU and by memory.
    process_count: int = Field(ge=0)
    processes: list[ProcessLoad]
    # Every session that has a process running, the busiest first.
    sessions: list[SessionLoad]


# As typed in a form: enough to catch a slip, since nothing is ever sent to it.
type Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$"
    ),
]
type PersonName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
]
# As long as the one `./wolf password` takes.
type NewPassword = Annotated[str, StringConstraints(min_length=12, max_length=1024)]


class Person(Message):
    """Somebody who uses this deployment."""

    id: str
    # Both empty until they say them: an invitation knows only the address, and the
    # administrator of a deployment nobody else uses, neither.
    name: str = ""
    email: str = ""
    # Invited, and yet to take the invitation.
    invited: bool = False
    # No longer here: known only for what they did.
    gone: bool = False


class PersonChange(Message):
    """What a person says of themselves. A new password asks for the one they have. A field
    left out stays as it is."""

    name: PersonName | None = None
    email: Email | None = None
    password: NewPassword | None = None
    current: str = ""


class GitHubAccount(Message):
    """The account of GitHub what a person has an agent do goes out under."""

    # `unavailable`: the server has no GitHub CLI, which is what connects one.
    state: Literal["unavailable", "disconnected", "connecting", "connected"]
    login: str = ""
    # While it connects: what to type, and the page of GitHub to type it in.
    code: str = ""
    address: str = ""


class Address(Message):
    """The person meant, by their e-mail address."""

    email: Email


class Invitation(Message):
    """What lets a person in to choose a name and a password, once. Whoever made it hands it
    over: this deployment sends no mail."""

    person: Person
    token: str
    expires_at: float


class Ticket(Message):
    """An invitation as the person holding it brings it."""

    token: str


class Joining(Ticket):
    name: PersonName
    password: NewPassword


class Shared(Message):
    """A project shared, and the invitation to hand over when the person is new here."""

    project: Project
    invitation: Invitation | None = None


class Entry(Message):
    """A browser a person is logged in on."""

    id: str
    # What it said it is when it logged in.
    agent: str
    created_at: float
    seen_at: float
    # Whether it is the one asking.
    current: bool = False


class Access(Message):
    """Whether this deployment asks for a login, and who the caller is once logged in."""

    login: bool
    authenticated: bool
    # Whether several people use it: the login then asks who comes in.
    shared: bool = False
    person: Person | None = None


class Login(Message):
    # Empty: the administrator.
    email: str = ""
    password: str


class Problem(Message):
    code: str
    message: str


BROWSER_INPUT: TypeAdapter[BrowserInput] = TypeAdapter(BrowserInput)


class TerminalSize(Message):
    """How many characters fit across the terminal of the viewer, and how many lines."""

    type: Literal["resize"] = "resize"
    cols: int = Field(ge=1, le=1000)
    rows: int = Field(ge=1, le=1000)


class TerminalCommand(Message):
    """A command to leave written at the prompt, for the person to run with a key of their own.
    Only when the shell is waiting at its prompt: never into a program that is open in it."""

    type: Literal["command"] = "command"
    command: str = Field(min_length=1, max_length=4096, pattern=r"^[^\r\n]*$")


type TerminalInput = Annotated[TerminalSize | TerminalCommand, Field(discriminator="type")]

TERMINAL_INPUT: TypeAdapter[TerminalInput] = TypeAdapter(TerminalInput)


class TerminalWritten(Message):
    """Whether a `command` was left at the prompt, or the shell had a program open in it."""

    type: Literal["written"] = "written"
    written: bool


class Transcript(Message):
    """All that was said so far in a dictation. Its end may still read otherwise, until `done`."""

    text: str
    done: bool = False


type Language = Literal["en", "es"]


class Speech(Message):
    """Something to say aloud: a piece of a message, short enough to be heard soon."""

    text: Annotated[str, StringConstraints(min_length=1, max_length=600)]
    language: Language


class Greeting(Message):
    """Something he may pick up with. Its recording never changes: another one has another id."""

    id: str
    text: str


class CallOpened(Message):
    """The other end picked up. With this id a call whose link dropped is taken up again."""

    type: Literal["opened"] = "opened"
    call: str


class CallHeard(Message):
    """All the person said so far. `done`: it is what the agent is told, or nothing when it was
    not for them."""

    type: Literal["heard"] = "heard"
    text: str
    done: bool = False


class CallThinking(Message):
    """The agent works on what it was told, and with which tool, when it uses one."""

    type: Literal["thinking"] = "thinking"
    tool: str = ""


class CallAnswered(Message):
    """The agent is done with what it was told, and all it had to say was heard."""

    type: Literal["answered"] = "answered"


class CallSpoken(Message):
    """What the agent says next. Its sound follows as bytes: the number of the piece in four of
    them, the highest first, and a WAV file. Each `played` says that one was heard."""

    type: Literal["spoken"] = "spoken"
    piece: int = Field(ge=0)
    text: str


class CallDucked(Message):
    """The person may be breaking in: the voice of the agent goes low, or comes back."""

    type: Literal["ducked"] = "ducked"
    low: bool


class CallHushed(Message):
    """The person broke in: nothing of what is still to be heard is."""

    type: Literal["hushed"] = "hushed"


class CallActed(Message):
    """The agent started a session or wrote to one, as it was told to."""

    type: Literal["acted"] = "acted"
    session: str
    title: str
    started: bool


class CallEnded(Message):
    type: Literal["ended"] = "ended"
    # `said`: they said goodbye. `quiet`: nobody spoke for long. `refused`: the account is at its
    # limit. `elsewhere`: the person called from another place. `failed`: this end broke.
    why: Literal["said", "quiet", "refused", "elsewhere", "failed"]


type CallOutput = Annotated[
    CallOpened
    | CallHeard
    | CallThinking
    | CallAnswered
    | CallSpoken
    | CallDucked
    | CallHushed
    | CallActed
    | CallEnded,
    Field(discriminator="type"),
]


class CallPlayed(Message):
    type: Literal["played"] = "played"
    piece: int = Field(ge=0)


class CallHangUp(Message):
    type: Literal["hang.up"] = "hang.up"


type CallInput = Annotated[CallPlayed | CallHangUp, Field(discriminator="type")]

CALL_OUTPUT: TypeAdapter[CallOutput] = TypeAdapter(CallOutput)
CALL_INPUT: TypeAdapter[CallInput] = TypeAdapter(CallInput)


class _FieldsUntitled(GenerateJsonSchema):
    """A title on every field becomes a type of its own in generated code."""

    def field_title_should_be_set(self, schema: CoreSchema) -> bool:
        return False


def schema() -> dict[str, Any]:
    """Every model a client needs, as the definitions of one JSON Schema."""
    models = (
        Project,
        ProjectChange,
        ProjectRequest,
        SessionRequest,
        SessionChange,
        SessionInfo,
        LastSaid,
        Job,
        JobChange,
        Change,
        BrowserState,
        BrowserClipboard,
        BrowserList,
        BrowserCursor,
        BrowserStatus,
        TerminalWritten,
        Transcript,
        Speech,
        Greeting,
        PushKey,
        Device,
        Notice,
        Options,
        RewindRequest,
        VersionRequest,
        Frame,
        UsageStatus,
        SettingsChange,
        DeploymentSettings,
        Analytics,
        MachineReading,
        Access,
        Login,
        Person,
        PersonChange,
        GitHubAccount,
        Address,
        Invitation,
        Ticket,
        Joining,
        Shared,
        Entry,
        Problem,
    )
    _, served = models_json_schema(
        [(model, "serialization") for model in models], schema_generator=_FieldsUntitled
    )
    event = EVENT.json_schema(schema_generator=_FieldsUntitled)
    command = COMMAND.json_schema(schema_generator=_FieldsUntitled)
    browsing = BROWSER_INPUT.json_schema(schema_generator=_FieldsUntitled)
    typing = TERMINAL_INPUT.json_schema(schema_generator=_FieldsUntitled)
    telling = CALL_OUTPUT.json_schema(schema_generator=_FieldsUntitled)
    calling = CALL_INPUT.json_schema(schema_generator=_FieldsUntitled)
    definitions = (
        served["$defs"]
        | event.pop("$defs")
        | command.pop("$defs")
        | browsing.pop("$defs")
        | typing.pop("$defs")
        | telling.pop("$defs")
        | calling.pop("$defs")
    )
    inputs = {
        "BrowserInput": browsing,
        "TerminalInput": typing,
        "CallOutput": telling,
        "CallInput": calling,
    }
    return {
        "$id": f"mr-wolf/api/v{VERSION}",
        "$defs": definitions | {"Event": event, "Command": command} | inputs,
    }


if __name__ == "__main__":
    print(json.dumps(schema(), indent=2))
