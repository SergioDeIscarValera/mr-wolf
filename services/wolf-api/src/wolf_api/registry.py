"""Where the API keeps its sessions. Memory today, behind what a store must offer."""

from typing import Protocol

from wolf_api.errors import ApiError
from wolf_api.sessions import LiveSession


class SessionRegistry(Protocol):
    def add(self, session: LiveSession) -> None: ...

    def get(self, session_id: str) -> LiveSession: ...

    def all(self) -> list[LiveSession]: ...

    def remove(self, session_id: str) -> LiveSession: ...


class MemoryRegistry(SessionRegistry):
    def __init__(self) -> None:
        self._sessions: dict[str, LiveSession] = {}

    def add(self, session: LiveSession) -> None:
        self._sessions[session.id] = session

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
        return session
