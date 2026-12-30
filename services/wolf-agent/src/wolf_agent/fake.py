"""A scripted engine, for the tests of whatever holds an engine."""

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path

from wolf_agent.engine import AskedBy, CallSpec, Engine, Session, SessionSpec, unnoted
from wolf_contracts import engine as wire

type Reading = wire.UsageReported | Exception | None


class FakeSession(Session):
    """A turn stays open until the test emits its end or it is cancelled."""

    def __init__(self) -> None:
        self.queue: asyncio.Queue[wire.Event | None] = asyncio.Queue()
        self.received: list[wire.Command] = []

    async def events(self) -> AsyncIterator[wire.Event]:
        while (event := await self.queue.get()) is not None:
            yield event

    async def send(self, command: wire.Command) -> None:
        self.received.append(command)
        if isinstance(command, wire.Cancel):
            self.queue.put_nowait(wire.TurnFinished(outcome="cancelled", detail=command.reason))

    async def close(self) -> None:
        self.queue.put_nowait(None)


class FakeEngine(Engine):
    def __init__(self, *readings: Reading) -> None:
        self.readings = list(readings)
        self.opened: list[tuple[SessionSpec, FakeSession]] = []
        self.calls: list[tuple[CallSpec, FakeSession]] = []
        self.spends: list[wire.Spend] = []
        self.forgotten: list[Path] = []

    @property
    def session(self) -> FakeSession:
        return self.opened[-1][1]

    async def open(self, spec: SessionSpec) -> FakeSession:
        self.opened.append((spec, FakeSession()))
        return self.session

    async def call(self, spec: CallSpec) -> FakeSession:
        self.calls.append((spec, FakeSession()))
        return self.calls[-1][1]

    async def usage(self) -> wire.UsageReported | None:
        reading = self.readings.pop(0)
        if isinstance(reading, Exception):
            raise reading
        return reading

    async def models(self) -> list[wire.ModelOption]:
        return [wire.ModelOption(id="haiku", name="Haiku", efforts=["low", "medium"])]

    async def spending(self, under: Path, asked_by: AskedBy = unnoted) -> list[wire.Spend]:
        return [spend for spend in self.spends if Path(spend.cwd).is_relative_to(under)]

    async def forget(self, cwd: Path) -> None:
        self.forgotten.append(cwd)
