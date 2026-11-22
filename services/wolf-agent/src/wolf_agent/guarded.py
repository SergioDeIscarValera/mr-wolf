"""Any engine, held to the usage limits of the deployment."""

import asyncio
from collections.abc import AsyncIterator

from wolf_agent.engine import Engine, Session, SessionSpec
from wolf_agent.usage import UsageGuard
from wolf_contracts import engine as wire


class GuardedSession(Session):
    def __init__(self, inner: Session, engine: GuardedEngine) -> None:
        self._inner, self._engine = inner, engine
        self._events: asyncio.Queue[wire.Event | None] = asyncio.Queue()
        self.busy = False
        self._relay = asyncio.create_task(self._forward())

    async def events(self) -> AsyncIterator[wire.Event]:
        while (event := await self._events.get()) is not None:
            yield event

    async def send(self, command: wire.Command) -> None:
        if isinstance(command, wire.Prompt):
            if reason := await self._engine.refusal():
                self._events.put_nowait(wire.TurnFinished(outcome="refused", detail=reason))
                return
            self.busy = True
        await self._inner.send(command)

    async def close(self) -> None:
        self._engine.sessions.discard(self)
        await self._inner.close()
        await self._relay

    async def _forward(self) -> None:
        async for event in self._inner.events():
            self._events.put_nowait(event)
            if isinstance(event, wire.TurnFinished):
                self.busy = False
            if isinstance(event, wire.UsageReported):
                await self._engine.record(event)
        self._events.put_nowait(None)


class GuardedEngine(Engine):
    def __init__(self, inner: Engine, guard: UsageGuard) -> None:
        self._inner, self._guard = inner, guard
        self.sessions: set[GuardedSession] = set()
        self._measuring = asyncio.Lock()

    async def open(self, spec: SessionSpec) -> GuardedSession:
        session = GuardedSession(await self._inner.open(spec), self)
        self.sessions.add(session)
        return session

    async def usage(self) -> wire.UsageReported | None:
        return await self._inner.usage()

    async def refusal(self) -> str | None:
        if self._guard.stale:
            await self._measure()
        return self._guard.refusal()

    async def record(self, usage: wire.UsageReported) -> None:
        self._guard.record(usage)
        await self._enforce()

    async def _measure(self) -> None:
        async with self._measuring:
            if (usage := await self._inner.usage()) is not None:
                self._guard.record(usage)
        await self._enforce()

    async def _enforce(self) -> None:
        if reason := self._guard.refusal():
            for session in [session for session in self.sessions if session.busy]:
                await session.send(wire.Cancel(reason=reason))
