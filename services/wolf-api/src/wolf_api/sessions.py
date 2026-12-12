"""The sessions the API holds: each one numbers its events so a reader can resume."""

import asyncio
import base64
import binascii
import contextlib
import logging
import time
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Literal, Protocol
from uuid import uuid4

from wolf_agent.engine import Browser, EngineError, Rewind, Session, SessionSpec
from wolf_agent.persona import TERMINAL, WOLFE, browser_note
from wolf_api import leftovers
from wolf_api.errors import ApiError
from wolf_api.jobs import Jobs
from wolf_api.journal import Journal
from wolf_api.scratch import Scratch
from wolf_api.settings import Settings
from wolf_contracts.api import (
    Frame,
    RewindRequest,
    Rewound,
    SessionInfo,
    SessionRequest,
    VersionRequest,
)
from wolf_contracts.engine import (
    Command,
    Event,
    Job,
    JobOrder,
    JobReply,
    JobsAnswer,
    JobsRequest,
    Media,
    MediaShared,
    Peer,
    PeerMessage,
    PeerReply,
    PeersAnswer,
    PeersRequest,
    PermissionAnswer,
    PermissionRequest,
    Prompt,
    PromptTaken,
    QuestionAnswer,
    QuestionRequest,
    SessionStarted,
    TaskFinished,
    TaskStarted,
    Text,
    ToolCall,
    ToolResult,
    TurnFinished,
)

type Opener = Callable[[SessionSpec], Awaitable[Session]]
log = logging.getLogger(__name__)
INTERRUPTED = "The API restarted during this turn."


def projects(settings: Settings) -> dict[str, Path]:
    """The directories right under the root: nothing else can be named."""
    children = sorted(settings.projects_root.iterdir())
    return {path.name: path for path in children if path.is_dir() and path.name[0] != "."}


def browser_for(settings: Settings, name: str | None) -> Browser | None:
    """The browser a session gets: the one named, the one of the deployment when none is, or
    none when it asks for none or the deployment has no browser."""
    known = settings.browsers
    if known is None or name == "":
        return None
    if not known:
        # Browsers are on and none is named: any that is connected.
        return Browser()
    wanted = name or settings.default_browser
    if wanted not in known:
        raise ApiError(
            422, "unknown_browser", f"No browser {wanted}. There are: {', '.join(known)}."
        )
    return Browser(wanted, known[wanted])


def spec_for(settings: Settings, request: SessionRequest) -> SessionSpec:
    directory = projects(settings).get(request.project)
    if directory is None:
        raise ApiError(404, "project_not_found", f"No project {request.project}.")
    browser = browser_for(settings, request.browser)
    rules = WOLFE + TERMINAL if settings.terminal else WOLFE
    return SessionSpec(
        cwd=directory,
        resume=request.resume,
        instructions=rules + browser_note(browser) if browser else rules,
        model=request.model or settings.model,
        effort=request.effort or settings.effort,
        browser=browser,
        permissions=settings.permissions,
        terminal=settings.terminal,
        coauthor=settings.coauthor,
    )


TITLE_LENGTH = 60
# What a session is told at once about a message it sends to another.
DELIVERED = (
    "Delivered. Its answer will arrive in this conversation as a message from that session. "
    "Do not wait for it or ask again: go on with the rest."
)
QUEUED = (
    "That session is in the middle of a turn: your message waits and is read when the turn "
    "ends. Its answer will arrive in this conversation as a message from that session."
)
# The largest media a transcript keeps. A larger one is named and dropped.
MEDIA_BYTES = 25 * 1024 * 1024


def _runs(job: Job) -> str:
    if job.paused:
        return "It is paused."
    if job.next_at is None:
        return "It never runs again."
    return f"It runs next on {datetime.fromtimestamp(job.next_at):%A %Y-%m-%d at %H:%M}."


def _resumed(frame: Frame) -> str | None:
    """The engine session a frame says the conversation goes on in, if it says one."""
    match frame.event:
        case SessionStarted(session_id=started):
            return started
        case Rewound(restored=str(), resumes=resumes):
            return resumes
    return None


def _title(prompt: str | None) -> str | None:
    """A session is named by how its first prompt starts: one line, cut at a word."""
    line = next(iter((prompt or "").strip().splitlines()), "").strip()
    if len(line) <= TITLE_LENGTH:
        return line or None
    return line[:TITLE_LENGTH].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"


@dataclass(frozen=True, eq=False)
class Letter:
    """A message from one session to another: a question, or the answer to one."""

    text: str
    sender: LiveSession
    # The question this answers. None when it is itself a question, owed an answer.
    answers: str | None = None


class Board(Protocol):
    """Where a session finds the others."""

    def all(self) -> list[LiveSession]: ...


class LiveSession:
    """A session and its transcript. Its engine session starts with `connect`, or on its next
    prompt when it was brought back from a journal."""

    def __init__(
        self,
        project: str,
        spec: SessionSpec,
        opener: Opener,
        session_id: str | None = None,
        frames: Sequence[Frame] = (),
        active_at: float | None = None,
        job: str | None = None,
        read: int = 0,
        title: str | None = None,
        archived: bool = False,
    ) -> None:
        self.id = session_id or uuid4().hex
        self.project, self.spec = project, spec
        # The job that opened it, by name, and where the jobs are once it is among the sessions.
        self.job = job
        self.archived = archived
        # Awaited before each turn: whatever the session needs up before it starts.
        self.waking: Callable[[LiveSession], Awaitable[None]] | None = None
        # Called when what the session says of itself changes, and what it last said.
        self.changed: Callable[[], None] | None = None
        self._told: SessionInfo | None = None
        # How many streams carry the session to somebody right now.
        self.readers = 0
        # How far into the transcript a person has read, and the requests that wait for one.
        self._seen = read
        self._waits: set[str] = set()
        # The tasks the agent left running beside its turns: they end with its engine.
        self._tasks: set[str] = set()
        # The prompts that wait behind the work for the engine to take them in, by id.
        self._queued: set[str] = set()
        self.jobs: Jobs | None = None
        self.state: Literal["idle", "busy", "closed"] = "idle"
        self.journal: Journal | None = None
        self._opener = opener
        self._session: Session | None = None
        # Held while an engine starts: whoever else wants one waits for that one.
        self._starting = asyncio.Lock()
        # Every frame, or None while only the journal holds them; how many there are, either way.
        self._frames: list[Frame] | None = list(frames)
        self._count = len(frames)
        self._changed = asyncio.Condition()
        self._collecting: asyncio.Task[None] | None = None
        # Where the other sessions are, once this one is among them, and what it asks of them.
        self.board: Board | None = None
        # What the session started and does not wait for, held until it is done.
        self._errands: set[asyncio.Task[object]] = set()
        # Whether the session is being closed on purpose, and not left by its engine.
        self._closing = False
        # Messages from other sessions that arrived during a turn, in the order they came.
        self._inbox: deque[Letter] = deque()
        # The question the turn in progress owes an answer to, and what it has said so far.
        self._owes: Letter | None = None
        self._said: list[str] = []
        self._active_at = time.monotonic()
        # The same moment on the clock a person reads, to tell sessions apart by age.
        self.active_at = active_at if active_at is not None else time.time()
        # The media of a session without a journal. With one, they are in the journal.
        self._scratch = Scratch()
        # What each media of the session is, by its id: from its frames, and from what is attached.
        self._known: dict[str, Media] = {
            media.id: media
            for frame in frames
            if isinstance(frame.event, Prompt | ToolResult | MediaShared)
            for media in frame.event.media
            if media.id
        }
        prompts = (frame.event.text for frame in frames if isinstance(frame.event, Prompt))
        # The name a person gave it, or else how its first prompt starts.
        self.title = title or _title(next(prompts, None))
        # The engine session the next engine picks up from: the one the last engine started,
        # or the one of a version brought back after it.
        self._resumes = next(
            (resumed for frame in reversed(frames) if (resumed := _resumed(frame))), None
        )
        # Where the next engine takes the conversation up, when not at the end of `_resumes`.
        self._rewind: Rewind | None = None

    async def connect(self) -> None:
        """Starts the engine session, picking up where the last one of this session left off."""
        resume, rewind = self._resumes or self.spec.resume, self._rewind
        spec = replace(self.spec, resume=resume, mark=self.id, rewind=rewind)
        self._session = await self._opener(spec)
        self._collecting = asyncio.create_task(self._collect(self._session))
        if rewind is not None:
            await self._record(Rewound(prompt_id=rewind.prompt, left=resume, files=rewind.files))

    async def rewind(self, request: RewindRequest) -> None:
        """Says a prompt again, as it was or edited, from the point of the conversation it was
        said: what came after it is left as a version to come back to."""
        self._still()
        async with self._starting:
            await self.rest(after=0, quiet=False)
            left = (
                frame.event.left for frame in self._transcript if isinstance(frame.event, Rewound)
            )
            earlier = tuple(dict.fromkeys(session for session in left if session))
            self._rewind = Rewind(request.prompt_id, request.files, earlier)
            try:
                await self.connect()
            finally:
                self._rewind = None
        await self.send(Prompt(text=request.text, media=request.media))

    async def show(self, request: VersionRequest) -> None:
        """Brings back a version of the conversation that was left, in place of the one shown."""
        self._still()
        left = [
            frame.event
            for frame in self._transcript
            if isinstance(frame.event, Rewound) and frame.event.prompt_id == request.prompt_id
        ]
        if not left:
            raise ApiError(404, "version_not_found", "No version starts with that message.")
        async with self._starting:
            await self.rest(after=0, quiet=False)
            here, self._resumes = self._resumes or self.spec.resume, left[-1].left
            back = Rewound(
                prompt_id=request.instead,
                left=here,
                restored=request.prompt_id,
                resumes=self._resumes,
            )
            await self._record(back)

    def _still(self) -> None:
        """Refuses to change the conversation of a session that is closed or at work."""
        if self.state == "closed":
            raise ApiError(409, "session_closed", "This session is closed.")
        if self.working:
            raise ApiError(409, "turn_running", "Wait for the turn to end, or stop it.")

    async def _engine(self) -> None:
        async with self._starting:
            if self._session is None:
                await self.connect()

    async def wake(self) -> None:
        """Starts the engine of an idle session ahead of the prompt a person is writing, so
        the prompt finds it up. Untouched for as long as any other, it is let go again."""
        self._active_at = time.monotonic()
        if not self._closing:
            await self._engine()

    def keep(self, journal: Journal) -> None:
        """From here on every frame is written down too."""
        self.journal = journal
        journal.start(self.info, self._transcript)
        for kept in self._scratch.kept():
            journal.put(kept.name, kept.read_bytes())
        self._scratch.delete()

    def media(self, media_id: str) -> tuple[Media, Path]:
        """A media of this session and the file of its bytes. Only what the session knows can
        be read."""
        known = self._known.get(media_id)
        path = (self.journal or self._scratch).path(media_id)
        if known is None or path is None:
            raise ApiError(404, "media_not_found", "That file is not part of this session.")
        return known, path

    def upload(self, mime: str, name: str, data: bytes) -> Media:
        """Takes a file the person wants to attach to a prompt, and names it by a new id."""
        if not data:
            raise ApiError(422, "invalid_request", "The file is empty.")
        if len(data) > MEDIA_BYTES:
            raise ApiError(413, "media_too_large", f"A file is {MEDIA_BYTES} bytes at most.")
        return self._keep(Media(mime=mime, name=name), data)

    def _keep(self, media: Media, data: bytes) -> Media:
        media_id = uuid4().hex
        (self.journal or self._scratch).put(media_id, data)
        kept = media.model_copy(update={"data": None, "id": media_id, "size": len(data)})
        self._known[media_id] = kept
        return kept

    def _put(self, media: Media) -> Media | None:
        """Puts the bytes an engine handed over away and returns what a transcript holds."""
        try:
            data = base64.b64decode(media.data or "", validate=True)
        except binascii.Error:
            return None
        if not data or len(data) > MEDIA_BYTES:
            return None
        return self._keep(media, data)

    def _attached(self, prompt: Prompt) -> tuple[Prompt, Prompt]:
        """A prompt as the transcript keeps it, by id, and as the engine needs it, with bytes."""
        kept, sent = [], []
        for asked in prompt.media:
            media, path = self.media(asked.id or "")
            kept.append(media)
            data = base64.b64encode(path.read_bytes()).decode()
            sent.append(media.model_copy(update={"data": data}))
        return prompt.model_copy(update={"media": kept}), prompt.model_copy(update={"media": sent})

    async def interrupted(self) -> None:
        """Ends a turn the process died in the middle of, and drops the prompts that waited
        behind it, so no reader waits for them."""
        running, queued = False, set[str]()
        for frame in self._transcript:
            match frame.event:
                case Prompt(queued=True, id=waiting):
                    queued.add(waiting)
                case Prompt():
                    running = True
                case PromptTaken(prompt_id=taken):
                    running = True
                    queued.discard(taken)
                case TurnFinished(dropped=dropped):
                    running = False
                    queued.difference_update(dropped)
        if running or queued:
            end = TurnFinished(outcome="failed", detail=INTERRUPTED, dropped=sorted(queued))
            await self._record(end)

    @property
    def working(self) -> bool:
        """Whether the agent is at work, or holds prompts it has yet to take in."""
        return self.state == "busy" or bool(self._queued)

    @property
    def said(self) -> int:
        """How many frames its transcript holds."""
        return self._count

    @property
    def info(self) -> SessionInfo:
        return SessionInfo(
            id=self.id,
            project=self.project,
            state=self.state,
            model=self.spec.model,
            effort=self.spec.effort,
            title=self.title,
            active_at=self.active_at,
            browser=self.spec.browser.name if self.spec.browser else "",
            job=self.job,
            # With a stream open, what was just recorded is on its way to somebody.
            unread=self._count > self._seen and self.readers == 0,
            waiting=bool(self._waits),
            archived=self.archived,
        )

    def rename(self, title: str) -> None:
        """Takes the name a person gives it: what it is listed by, and what the other
        sessions know it by."""
        self.title = title
        if self.journal is not None:
            self.journal.describe(self.info)
        self.tell()

    def archive(self, archived: bool) -> None:
        """Puts the session away as concluded, or brings it back. Away, it holds no engine and
        leaves nothing running."""
        self.archived = archived
        if self.journal is not None:
            self.journal.describe(self.info)
        self.tell()
        if archived:
            self.unload()
            self.let_go()

    def let_go(self) -> None:
        """Lets go of the engine of an idle session and of whatever it left running, without
        waiting for them to end, which takes a second or more. The next prompt starts another
        engine either way."""
        self._soon(self._put_away())

    async def _put_away(self) -> None:
        await self.rest(0)
        if self._session is None and self.state == "idle":
            await self._end_leftovers()

    async def end(self) -> None:
        """Closes the session for good: whatever it left running goes with it."""
        await self.close()
        await self._end_leftovers()

    async def _end_leftovers(self) -> None:
        if ended := await leftovers.end(self.id):
            log.info("session %s ended %d processes it left running", self.id, ended)

    @property
    def _transcript(self) -> list[Frame]:
        """Every frame, read back from the journal when it was let go."""
        if self._frames is None:
            assert self.journal is not None
            _, self._frames = self.journal.read()
        return self._frames

    def unload(self) -> None:
        """Lets go of the transcript of a session nobody is reading: it stays on disk, takes
        what the session says next there, and is read back when somebody opens it."""
        if self.readers == 0 and self.journal:
            self._frames = None

    def read(self, seq: int) -> None:
        """Notes that a person was shown the transcript up to that frame."""
        if seq > self._seen:
            self._seen = seq
            if self.journal is not None:
                self.journal.mark(seq)

    def tell(self) -> None:
        """Lets whoever listens know, when what the session says of itself is not what it
        last said. When it was last active does not count: that moves with every frame."""
        said = self.info.model_copy(update={"active_at": 0})
        if said != self._told and self.changed is not None:
            self._told = said
            self.changed()

    async def write(self, *entries: Prompt | TurnFinished) -> None:
        """Puts in the transcript what never reached an engine: a prompt and why it did not."""
        for entry in entries:
            await self._record(entry)

    async def send(self, command: Command, told: str | None = None) -> None:
        """Hands a command to the session. `told` is what the engine reads in place of the
        text of a prompt, when the transcript and the agent need different words."""
        if self.state == "closed":
            raise ApiError(409, "session_closed", "This session is closed.")
        if isinstance(command, Prompt):
            # Known by its id to the engine: when it is taken in, and where to go back before it.
            queued = self.working
            command = command.model_copy(update={"id": str(uuid4()), "queued": queued})
            # Before anything starts: a file that is not of this session stops the prompt.
            kept, command = self._attached(command)
            if told is not None:
                command = command.model_copy(update={"text": told})
            elif not queued:
                # The person speaks: whatever this turn says is for them, not for a session.
                self._owes = None
            if queued:
                self._queued.add(command.id)
            else:
                await self._start()
            await self._record(kept)
        if isinstance(command, PermissionAnswer | QuestionAnswer):
            self._waits.discard(command.request_id)
            self.tell()
        if self._session is not None:
            if isinstance(command, QuestionAnswer):
                # Part of the transcript: every reader sees what was chosen.
                await self._record(command)
            await self._session.send(command)

    async def _start(self) -> None:
        self.state = "busy"
        try:
            if self.waking is not None:
                await self.waking(self)
            await self._engine()
        except BaseException:
            self.state = "idle"
            raise

    async def frames(self, after: int = 0) -> AsyncIterator[Frame]:
        """Every frame past `after`, then the new ones until the session closes."""
        async for ready in self.batches(after):
            for frame in ready:
                yield frame

    async def batches(self, after: int = 0) -> AsyncIterator[list[Frame]]:
        """The frames past `after` in one go, then the new ones as they come, together when
        they come together, until the session closes."""
        while True:
            async with self._changed:
                while after >= self._count and self.state != "closed":
                    await self._changed.wait()
            ready = self._transcript[after:]
            if not ready:
                return
            yield ready
            after += len(ready)

    async def change(self, spec: SessionSpec) -> None:
        """Sets what the session runs on and may drive from its next turn.

        The engine is let go: the next prompt starts one on the new settings, which resumes
        this conversation.
        """
        self._still()
        # An engine on its way starts on the settings it was given: it is let go once it is up.
        async with self._starting:
            self.spec = replace(spec, resume=self.spec.resume)
            if self.journal is not None:
                self.journal.describe(self.info)
            await self.rest(after=0, quiet=False)
        await self._record()

    def _peers(self) -> list[LiveSession]:
        return [other for other in (self.board.all() if self.board else []) if other is not self]

    async def deliver(self, letter: Letter) -> bool:
        """Takes a message from another session: read at once when idle, when its turn ends
        when not. Says whether it had to wait."""
        if self.state == "closed" or self._closing:
            # On its way out its engine is gone too: a message read now has nobody to read it.
            raise ApiError(409, "session_closed", "That session is closed.")
        if self.working or self._inbox:
            self._inbox.append(letter)
            return True
        await self._read(letter)
        return False

    async def _read(self, letter: Letter) -> None:
        """Starts the turn a message from another session asks for."""
        name = letter.sender.title or letter.sender.project
        if letter.answers is None:
            note = (
                f"Message from the session “{name}” of this control room. What you say in "
                "this turn goes back to it as your answer."
            )
        else:
            note = (
                f"The session “{name}” answers your message “{_title(letter.answers)}”. "
                "Nothing goes back to it unless you message it again."
            )
        # A question is owed an answer when its turn ends. An answer is owed nothing.
        self._owes, self._said = (letter if letter.answers is None else None), []
        await self.send(Prompt(text=letter.text, sender=name), told=f"[{note}]\n\n{letter.text}")

    def _post(self, to: LiveSession, letter: Letter) -> None:
        """Hands a message to another session without waiting on it. One that closed gets none."""

        async def post() -> None:
            with contextlib.suppress(ApiError):
                await to.deliver(letter)

        self._soon(post())

    def _soon(self, work: Coroutine[None, None, object]) -> None:
        task = asyncio.create_task(work)
        self._errands.add(task)
        task.add_done_callback(self._errands.discard)

    async def _after(self, end: TurnFinished) -> None:
        """What a turn leaves to do: send back the answer it owed, and read what waited."""
        owed, self._owes = self._owes, None
        if owed is not None:
            said = "\n\n".join(self._said) or "It finished and said nothing."
            if end.outcome != "completed":
                said = f"Its turn was {end.outcome}. {end.detail or ''}".strip()
            self._post(owed.sender, Letter(text=said, sender=self, answers=owed.text))
        if self._inbox and not self.working:
            letter = self._inbox.popleft()
            try:
                await self._read(letter)
            except (ApiError, EngineError) as error:
                if letter.answers is None:
                    why = f"It could not read your message: {error}"
                    self._post(letter.sender, Letter(text=why, sender=self, answers=letter.text))

    async def _relay(self, session: Session, message: PeerMessage) -> None:
        """Takes a message of this session to another, and says at once whether it arrived."""
        matching = [other for other in self._peers() if other.id.startswith(message.to)]
        try:
            if len(matching) != 1:
                known = ", ".join(other.id for other in self._peers()) or "none"
                raise ApiError(
                    404, "session_not_found", f"No session {message.to}. There are: {known}."
                )
            waited = await matching[0].deliver(Letter(text=message.text, sender=self))
            text, failed = (QUEUED if waited else DELIVERED), False
        except (ApiError, EngineError) as error:
            text, failed = str(error), True
        await session.send(PeerReply(request_id=message.request_id, text=text, failed=failed))

    def _ordered(self, order: JobOrder) -> JobReply:
        """Does what the agent orders about a job, and says what became of it."""
        try:
            if self.jobs is None:
                raise ApiError(409, "no_jobs", "This session cannot schedule jobs.")
            if order.action == "create":
                job = self.jobs.create(
                    self.project,
                    order.name or "",
                    order.prompt or "",
                    order.schedule or "",
                    self.spec.model,
                    self.spec.effort,
                )
                text = f"Scheduled “{job.name}”, job {job.id}, in the project {job.project}."
            elif order.action == "change":
                job = self.jobs.change(
                    order.job, order.name, order.prompt, order.schedule, order.paused
                )
                text = f"Changed “{job.name}”."
            else:
                job = self.jobs.delete(order.job)
                return JobReply(request_id=order.request_id, text=f"Deleted “{job.name}”.")
        except ApiError as error:
            return JobReply(request_id=order.request_id, text=str(error), failed=True)
        return JobReply(request_id=order.request_id, text=f"{text} {_runs(job)}")

    async def rest(self, after: float, quiet: bool = True) -> bool:
        """Lets go of the engine of a session nobody has touched for `after` seconds.

        An engine session is a process holding memory. The next prompt starts another, which
        resumes this one, so nothing is lost but a second of waiting. Unless it is let go on
        purpose, an engine with tasks running is kept, or they would end with it.
        """
        due = not quiet or (time.monotonic() - self._active_at >= after and not self._tasks)
        session, collecting = self._session, self._collecting
        if self.working or not due or session is None or collecting is None:
            return False
        self._session = self._collecting = None
        await session.close()
        await collecting
        return True

    async def close(self) -> None:
        for letter in (*self._inbox, *([self._owes] if self._owes else [])):
            if letter.answers is None:
                gone = "That session was closed before it answered your message."
                self._post(letter.sender, Letter(text=gone, sender=self, answers=letter.text))
        self._inbox.clear()
        self._owes = None
        self._closing = True
        if self._session is not None and self._collecting is not None:
            await self._session.close()
            await self._collecting
        else:
            self.state = "closed"
            await self._record()
        self._scratch.delete()

    async def _collect(self, session: Session) -> None:
        async for event in session.events():
            if isinstance(event, PeersRequest):
                peers = [
                    Peer(
                        id=other.id,
                        project=other.project,
                        title=other.title or "",
                        state=other.state,
                    )
                    for other in self._peers()
                ]
                await session.send(PeersAnswer(request_id=event.request_id, peers=peers))
                continue
            if isinstance(event, PeerMessage):
                # Apart from the reading of events: delivering may start a session.
                self._soon(self._relay(session, event))
                continue
            if isinstance(event, JobsRequest):
                jobs = self.jobs.all() if self.jobs else []
                await session.send(JobsAnswer(request_id=event.request_id, jobs=jobs))
                continue
            if isinstance(event, JobOrder):
                await session.send(self._ordered(event))
                continue
            if isinstance(event, PromptTaken):
                if event.prompt_id not in self._queued:
                    # A prompt that started a turn of its own: that turn is already known.
                    continue
                self._queued.discard(event.prompt_id)
            # What a sub-agent says is said to its agent, in a turn of its own or after one.
            own = isinstance(event, Text | ToolCall) and event.parent is None
            if own and isinstance(event, Text) and self._owes is not None:
                self._said.append(event.text)
            if (own or isinstance(event, PromptTaken)) and self.state == "idle":
                # The agent works with nobody asking, on what waited or what a task brought back.
                self.state = "busy"
            if isinstance(event, TurnFinished):
                self.state = "idle"
            await self._record(event)
            if isinstance(event, TurnFinished):
                await self._after(event)
        self._tasks.clear()
        if self._session is not session:
            # Put to rest: it stays open for its readers, and wakes on its next prompt.
            return
        if self._closing:
            self.state = "closed"
            await self._record()
            return
        # The engine went away by itself. The session stays, and starts another on its next
        # prompt: what it was in the middle of is ended, not left hanging.
        self._session = self._collecting = None
        if self.working:
            self.state = "idle"
            dropped, self._queued = sorted(self._queued), set()
            end = TurnFinished(
                outcome="failed", detail="The agent stopped before it finished.", dropped=dropped
            )
            await self._record(end)
            await self._after(end)

    async def _record(self, entry: Event | Prompt | QuestionAnswer | Rewound | None = None) -> None:
        self._active_at = time.monotonic()
        if isinstance(entry, ToolResult | MediaShared) and entry.media:
            # A transcript holds what a media is and where its bytes are, never the bytes.
            kept = [put for media in entry.media if (put := self._put(media)) is not None]
            entry = entry.model_copy(update={"media": kept})
        if isinstance(entry, PermissionRequest | QuestionRequest):
            self._waits.add(entry.request_id)
        if isinstance(entry, TurnFinished):
            # Nothing waits for an answer once its turn is over.
            self._waits.clear()
        if isinstance(entry, TaskStarted):
            self._tasks.add(entry.task_id)
        if isinstance(entry, TaskFinished):
            self._tasks.discard(entry.task_id)
        async with self._changed:
            if entry is not None:
                self.active_at = time.time()
                if self.title is None and isinstance(entry, Prompt):
                    self.title = _title(entry.text)
                if isinstance(entry, SessionStarted):
                    self._resumes = entry.session_id
                self._count += 1
                frame = Frame(seq=self._count, event=entry, at=self.active_at)
                if self._frames is not None:
                    self._frames.append(frame)
                if self.journal is not None:
                    self.journal.append(frame)
            self._changed.notify_all()
        self.tell()
