"""The sessions the API holds: each one numbers its events so a reader can resume."""

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Literal
from uuid import uuid4

from wolf_agent.engine import Session, SessionSpec
from wolf_agent.persona import WOLFE, browser_note
from wolf_api.errors import ApiError
from wolf_api.journal import Journal
from wolf_api.settings import Settings
from wolf_contracts.api import Frame, SessionInfo, SessionRequest
from wolf_contracts.engine import (
    Command,
    Effort,
    Event,
    Prompt,
    QuestionAnswer,
    SessionStarted,
    TurnFinished,
)

type Opener = Callable[[SessionSpec], Awaitable[Session]]
INTERRUPTED = "The API restarted during this turn."


def projects(settings: Settings) -> dict[str, Path]:
    """The directories right under the root: nothing else can be named."""
    children = sorted(settings.projects_root.iterdir())
    return {path.name: path for path in children if path.is_dir() and path.name[0] != "."}


def spec_for(settings: Settings, request: SessionRequest) -> SessionSpec:
    directory = projects(settings).get(request.project)
    if directory is None:
        raise ApiError(404, "project_not_found", f"No project {request.project}.")
    browsers = settings.browsers
    return SessionSpec(
        cwd=directory,
        resume=request.resume,
        instructions=WOLFE if browsers is None else WOLFE + browser_note(browsers),
        model=request.model or settings.model,
        effort=request.effort or settings.effort,
        browser=browsers is not None,
        permissions=settings.permissions,
    )


TITLE_LENGTH = 60


def _title(prompt: str | None) -> str | None:
    """A session is named by how its first prompt starts: one line, cut at a word."""
    line = next(iter((prompt or "").strip().splitlines()), "").strip()
    if len(line) <= TITLE_LENGTH:
        return line or None
    return line[:TITLE_LENGTH].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"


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
    ) -> None:
        self.id = session_id or uuid4().hex
        self.project, self.spec = project, spec
        self.state: Literal["idle", "busy", "closed"] = "idle"
        self.journal: Journal | None = None
        self._opener = opener
        self._session: Session | None = None
        self._frames = list(frames)
        self._changed = asyncio.Condition()
        self._collecting: asyncio.Task[None] | None = None
        self._active_at = time.monotonic()
        # The same moment on the clock a person reads, to tell sessions apart by age.
        self.active_at = active_at if active_at is not None else time.time()
        prompts = (frame.event.text for frame in self._frames if isinstance(frame.event, Prompt))
        self.title = _title(next(prompts, None))

    async def connect(self) -> None:
        """Starts the engine session, picking up where the last one of this session left off."""
        started = (frame.event for frame in reversed(self._frames))
        last = next((event for event in started if isinstance(event, SessionStarted)), None)
        resume = last.session_id if last else self.spec.resume
        self._session = await self._opener(replace(self.spec, resume=resume))
        self._collecting = asyncio.create_task(self._collect(self._session))

    def keep(self, journal: Journal) -> None:
        """From here on every frame is written down too."""
        self.journal = journal
        journal.start(self.info, self._frames)

    async def interrupted(self) -> None:
        """Ends a turn the process died in the middle of, so no reader waits for it."""
        running = False
        for frame in self._frames:
            if isinstance(frame.event, Prompt | TurnFinished):
                running = isinstance(frame.event, Prompt)
        if running:
            await self._record(TurnFinished(outcome="failed", detail=INTERRUPTED))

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
        )

    async def send(self, command: Command) -> None:
        if self.state == "closed":
            raise ApiError(409, "session_closed", "This session is closed.")
        if isinstance(command, Prompt):
            if self.state == "busy":
                raise ApiError(409, "turn_running", "A turn is already running in this session.")
            self.state = "busy"
            try:
                if self._session is None:
                    await self.connect()
            except BaseException:
                self.state = "idle"
                raise
            await self._record(command)
        if self._session is not None:
            if isinstance(command, QuestionAnswer):
                # Part of the transcript: every reader sees what was chosen.
                await self._record(command)
            await self._session.send(command)

    async def frames(self, after: int = 0) -> AsyncIterator[Frame]:
        """Every frame past `after`, then the new ones until the session closes."""
        while True:
            async with self._changed:
                while after >= len(self._frames) and self.state != "closed":
                    await self._changed.wait()
            ready = self._frames[after:]
            if not ready:
                return
            for frame in ready:
                yield frame
            after += len(ready)

    async def change(self, model: str | None, effort: Effort | None) -> None:
        """Sets what the session runs on from its next turn. What is not named stays.

        The engine is let go: the next prompt starts one on the new settings, which resumes
        this conversation.
        """
        if self.state == "closed":
            raise ApiError(409, "session_closed", "This session is closed.")
        if self.state == "busy":
            raise ApiError(409, "turn_running", "Wait for the turn to end, or stop it.")
        self.spec = replace(
            self.spec, model=model or self.spec.model, effort=effort or self.spec.effort
        )
        if self.journal is not None:
            self.journal.describe(self.info)
        await self.rest(after=0, quiet=False)
        await self._record()

    async def rest(self, after: float, quiet: bool = True) -> bool:
        """Lets go of the engine of a session nobody has touched for `after` seconds.

        An engine session is a process holding memory. The next prompt starts another, which
        resumes this one, so nothing is lost but a second of waiting.
        """
        waited = not quiet or time.monotonic() - self._active_at >= after
        session, collecting = self._session, self._collecting
        if self.state != "idle" or not waited or session is None or collecting is None:
            return False
        self._session = self._collecting = None
        await session.close()
        await collecting
        return True

    async def close(self) -> None:
        if self._session is None or self._collecting is None:
            self.state = "closed"
            await self._record()
            return
        await self._session.close()
        await self._collecting

    async def _collect(self, session: Session) -> None:
        async for event in session.events():
            if isinstance(event, TurnFinished):
                self.state = "idle"
            await self._record(event)
        if self._session is session:
            # It ended by itself or was closed. One put to rest stays open for its readers.
            self.state = "closed"
            await self._record()

    async def _record(self, entry: Event | Prompt | QuestionAnswer | None = None) -> None:
        self._active_at = time.monotonic()
        async with self._changed:
            if entry is not None:
                self.active_at = time.time()
                if self.title is None and isinstance(entry, Prompt):
                    self.title = _title(entry.text)
                frame = Frame(seq=len(self._frames) + 1, event=entry)
                self._frames.append(frame)
                if self.journal is not None:
                    self.journal.append(frame)
            self._changed.notify_all()
