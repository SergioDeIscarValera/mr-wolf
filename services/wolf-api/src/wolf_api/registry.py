"""Where the API keeps its sessions: in memory, or in memory and on disk."""

import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Protocol

from wolf_api.changes import Changes
from wolf_api.errors import ApiError
from wolf_api.jobs import Jobs
from wolf_api.journal import Journal, journals
from wolf_api.people.github import GitHub
from wolf_api.people.introductions import Introductions
from wolf_api.people.sharing import Sharing
from wolf_api.sessions import Entry, LiveSession, Opener, spec_for
from wolf_api.settings import Settings
from wolf_contracts.api import Changed, SessionRequest

log = logging.getLogger(__name__)


class SessionRegistry(Protocol):
    # The jobs every session it holds may schedule.
    jobs: Jobs | None
    # Which of the others each session may know of.
    sharing: Sharing | None
    # Who a person is, as each session tells its agent.
    introductions: Introductions | None
    # Whom each acts for in git.
    github: GitHub | None
    # Who is told when a session comes, goes or changes.
    changes: Changes[Changed] | None
    # What every session awaits before a turn.
    waking: Callable[[LiveSession], Awaitable[None]] | None
    # What is handed each thing any session records.
    hearing: Callable[[LiveSession, Entry], None] | None

    def add(self, session: LiveSession) -> None: ...

    def get(self, session_id: str) -> LiveSession: ...

    def all(self) -> list[LiveSession]: ...

    def remove(self, session_id: str) -> LiveSession: ...

    async def restore(self) -> None: ...


class MemoryRegistry(SessionRegistry):
    def __init__(self) -> None:
        self._sessions: dict[str, LiveSession] = {}
        self.jobs: Jobs | None = None
        self.sharing: Sharing | None = None
        self.introductions: Introductions | None = None
        self.github: GitHub | None = None
        self.changes: Changes[Changed] | None = None
        self.waking: Callable[[LiveSession], Awaitable[None]] | None = None
        self.hearing: Callable[[LiveSession, Entry], None] | None = None

    def add(self, session: LiveSession) -> None:
        self._sessions[session.id] = session
        # From here on it can find the others, and they it.
        session.board, session.jobs, session.changed = self, self.jobs, self._tell
        session.sharing, session.introductions = self.sharing, self.introductions
        session.waking, session.hearing = self.waking, self.hearing
        session.github = self.github
        self._tell()

    def get(self, session_id: str) -> LiveSession:
        try:
            return self._sessions[session_id]
        except KeyError:
            raise ApiError(404, "session_not_found", f"No session {session_id}.") from None

    def all(self) -> list[LiveSession]:
        return list(self._sessions.values())

    def remove(self, session_id: str) -> LiveSession:
        session = self.get(session_id)
        del self._sessions[session_id]
        self._tell()
        return session

    def _tell(self) -> None:
        if self.changes is not None:
            self.changes.tell("sessions")

    async def restore(self) -> None:
        """Memory holds nothing from before."""


class DiskRegistry(MemoryRegistry):
    """Sessions that outlive the process: each keeps a journal under `root`."""

    def __init__(self, root: Path, settings: Settings, opener: Opener) -> None:
        super().__init__()
        self._root, self._settings, self._opener = root, settings, opener

    async def restore(self) -> None:
        """Brings back what a previous process left: idle, with its transcript, no engine yet."""
        self._root.mkdir(mode=0o700, parents=True, exist_ok=True)
        for journal in journals(self._root):
            info = journal.info()
            request = SessionRequest(
                project=info.project, model=info.model, effort=info.effort, browser=info.browser
            )
            try:
                try:
                    spec = spec_for(self._settings, request)
                except ApiError as error:
                    if error.problem.code != "unknown_browser":
                        raise
                    # Its browser is no longer one of the deployment: it comes back with none.
                    spec = spec_for(self._settings, request.model_copy(update={"browser": ""}))
            except ApiError:
                log.warning(
                    "session %s is left on disk: its project %s is gone", info.id, info.project
                )
                continue
            session = LiveSession(
                info.project,
                spec,
                self._opener,
                info.id,
                journal.frames(),
                journal.written_at(),
                info.job,
                journal.marked(),
                info.title,
                info.archived,
                journal,
                info.owner,
            )
            await session.interrupted()
            super().add(session)

    def add(self, session: LiveSession) -> None:
        if session.project is not None:
            session.keep(Journal(self._root / session.id))
        super().add(session)

    def remove(self, session_id: str) -> LiveSession:
        session = super().remove(session_id)
        if session.journal is not None:
            session.journal.delete()
        return session
