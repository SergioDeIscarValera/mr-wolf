"""Any engine, held to the usage limits of the deployment."""

import asyncio
import logging
from collections.abc import AsyncIterator
from pathlib import Path

from wolf_agent.engine import AskedBy, CallSpec, Engine, Session, SessionSpec, unnoted
from wolf_agent.usage import UsageGuard
from wolf_contracts import engine as wire

log = logging.getLogger(__name__)
# A reading this recent is good enough to let a prompt through: the turns report their own.
PROMPT_FRESH = 30
# In a call a measurement would be heard as a silence, and what it could still spend is little.
CALL_FRESH = 300


class GuardedSession(Session):
    def __init__(self, inner: Session, engine: GuardedEngine, fresh: float) -> None:
        """`fresh`: how old, in seconds, a reading may be to let a prompt through."""
        self._inner, self._engine, self._fresh = inner, engine, fresh
        self._events: asyncio.Queue[wire.Event | None] = asyncio.Queue()
        self.busy = False
        self._relay = asyncio.create_task(self._forward())

    async def events(self) -> AsyncIterator[wire.Event]:
        while (event := await self._events.get()) is not None:
            yield event

    async def send(self, command: wire.Command) -> None:
        if isinstance(command, wire.Prompt):
            if reason := await self._engine.refusal(self._fresh):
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
        self._inner, self.guard = inner, guard
        self.sessions: set[GuardedSession] = set()
        self._measuring = asyncio.Lock()
        self._ahead: asyncio.Task[None] | None = None

    async def open(self, spec: SessionSpec) -> GuardedSession:
        return self._guarded(await self._inner.open(spec), PROMPT_FRESH)

    async def call(self, spec: CallSpec) -> GuardedSession:
        # Ahead of the first prompt, which would wait for it: the greeting is being heard.
        self._ahead = asyncio.create_task(self.measure(fresh=CALL_FRESH))
        return self._guarded(await self._inner.call(spec), CALL_FRESH)

    def _guarded(self, inner: Session, fresh: float) -> GuardedSession:
        session = GuardedSession(inner, self, fresh)
        self.sessions.add(session)
        return session

    async def usage(self) -> wire.UsageReported | None:
        return await self._inner.usage()

    async def models(self) -> list[wire.ModelOption]:
        return await self._inner.models()

    async def spending(self, under: Path, asked_by: AskedBy = unnoted) -> list[wire.Spend]:
        return await self._inner.spending(under, asked_by)

    async def forget(self, cwd: Path) -> None:
        await self._inner.forget(cwd)

    async def refusal(self, fresh: float = PROMPT_FRESH) -> str | None:
        await self.measure(fresh=fresh)
        return self.guard.refusal()

    async def watch(self, every: float) -> None:
        """Measures on a timer while turns run, so a long one cannot overspend."""
        while True:
            await asyncio.sleep(every)
            if any(session.busy for session in self.sessions):
                await self.measure()

    async def record(self, usage: wire.UsageReported) -> None:
        self.guard.record(usage)
        await self._enforce()

    async def measure(self, fresh: float = 0) -> None:
        """Reads the usage, unless a reading no older than `fresh` seconds is already held."""
        async with self._measuring:
            if self.guard.read_within(fresh):
                return
            try:
                usage = await self._inner.usage()
            except Exception:
                # A failed reading is no reading: the guard refuses once the last one ages.
                log.exception("usage could not be measured")
                usage = None
            if usage is not None:
                log.info("usage measured: %s", usage.model_dump_json())
                self.guard.record(usage)
        await self._enforce()

    async def _enforce(self) -> None:
        if reason := self.guard.refusal():
            for session in [session for session in self.sessions if session.busy]:
                await session.send(wire.Cancel(reason=reason))
