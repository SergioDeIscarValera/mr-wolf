"""The sessions the API holds: each one numbers its events so a reader can resume."""

import asyncio
from collections.abc import AsyncIterator
from typing import Literal
from uuid import uuid4

from wolf_agent.engine import Session, SessionSpec
from wolf_api.errors import ApiError
from wolf_contracts.api import Frame, SessionInfo
from wolf_contracts.engine import Command, Event, Prompt, TurnFinished


class LiveSession:
    def __init__(self, project: str, spec: SessionSpec, session: Session) -> None:
        self.id = uuid4().hex
        self.project, self.spec = project, spec
        self.state: Literal["idle", "busy", "closed"] = "idle"
        self._session = session
        self._frames: list[Frame] = []
        self._changed = asyncio.Condition()
        self._collecting = asyncio.create_task(self._collect())

    @property
    def info(self) -> SessionInfo:
        return SessionInfo(
            id=self.id,
            project=self.project,
            state=self.state,
            model=self.spec.model,
            effort=self.spec.effort,
        )

    async def send(self, command: Command) -> None:
        if self.state == "closed":
            raise ApiError(409, "session_closed", "This session is closed.")
        if isinstance(command, Prompt):
            if self.state == "busy":
                raise ApiError(409, "turn_running", "A turn is already running in this session.")
            self.state = "busy"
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

    async def close(self) -> None:
        await self._session.close()
        await self._collecting

    async def _collect(self) -> None:
        async for event in self._session.events():
            if isinstance(event, TurnFinished):
                self.state = "idle"
            await self._record(event)
        self.state = "closed"
        await self._record()

    async def _record(self, entry: Event | Prompt | None = None) -> None:
        async with self._changed:
            if entry is not None:
                self._frames.append(Frame(seq=len(self._frames) + 1, event=entry))
            self._changed.notify_all()
