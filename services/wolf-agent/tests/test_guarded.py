import asyncio
from collections.abc import AsyncIterator
from pathlib import Path

from wolf_agent.engine import Engine, Session, SessionSpec
from wolf_agent.guarded import GuardedEngine, GuardedSession
from wolf_agent.usage import UsageGuard
from wolf_contracts import engine as wire

SPEC = SessionSpec(cwd=Path("/srv/project"))
PROMPT = wire.Prompt(text="Clean the car.")
OVER = "The five_hour window is at 90% and its limit is 80%."
type Reading = wire.UsageReported | Exception | None


def usage(five_hour: float) -> wire.UsageReported:
    return wire.UsageReported(windows={"five_hour": wire.Window(used=five_hour, resets_at=0)})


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
        self.session = FakeSession()

    async def open(self, spec: SessionSpec) -> FakeSession:
        return self.session

    async def usage(self) -> wire.UsageReported | None:
        reading = self.readings.pop(0)
        if isinstance(reading, Exception):
            raise reading
        return reading


async def opened(*readings: Reading) -> tuple[GuardedSession, FakeEngine]:
    inner = FakeEngine(*readings)
    engine = GuardedEngine(inner, UsageGuard(limits={"five_hour": 0.8}))
    return await engine.open(SPEC), inner


async def test_a_prompt_under_the_limit_reaches_the_engine() -> None:
    session, inner = await opened(usage(0.5))
    await session.send(PROMPT)
    assert inner.session.received == [PROMPT]


async def test_a_prompt_over_the_limit_is_refused_before_the_engine_sees_it() -> None:
    session, inner = await opened(usage(0.9))
    await session.send(PROMPT)
    assert await anext(session.events()) == wire.TurnFinished(
        outcome="refused", detail="The five_hour window is at 90% and its limit is 80%."
    )
    assert inner.session.received == []


async def test_a_prompt_is_refused_when_the_usage_cannot_be_measured() -> None:
    session, _ = await opened(None)
    await session.send(PROMPT)
    assert await anext(session.events()) == wire.TurnFinished(
        outcome="refused", detail="The usage of the account is unknown."
    )


async def test_a_running_turn_is_stopped_when_its_own_usage_goes_over() -> None:
    session, inner = await opened(usage(0.5))
    await session.send(PROMPT)
    inner.session.queue.put_nowait(usage(0.85))
    seen = [event async for event in until_finished(session)]
    assert seen[-1] == wire.TurnFinished(
        outcome="cancelled", detail="The five_hour window is at 85% and its limit is 80%."
    )


async def until_finished(session: Session) -> AsyncIterator[wire.Event]:
    async for event in session.events():
        yield event
        if isinstance(event, wire.TurnFinished):
            await session.close()


async def test_a_long_turn_is_stopped_by_the_periodic_check() -> None:
    session, inner = await opened(usage(0.5), usage(0.6), usage(0.9))
    watch = asyncio.create_task(session._engine.watch(every=0.01))
    await session.send(PROMPT)
    seen = [event async for event in until_finished(session)]
    watch.cancel()
    assert seen == [wire.TurnFinished(outcome="cancelled", detail=OVER)]
    assert inner.readings == []


async def test_a_reading_that_fails_does_not_end_the_watch() -> None:
    session, _ = await opened(usage(0.5), RuntimeError("offline"), usage(0.9))
    watch = asyncio.create_task(session._engine.watch(every=0.01))
    await session.send(PROMPT)
    seen = [event async for event in until_finished(session)]
    watch.cancel()
    assert seen == [wire.TurnFinished(outcome="cancelled", detail=OVER)]


async def test_every_prompt_is_checked_against_a_new_reading() -> None:
    session, inner = await opened(usage(0.5), usage(0.9))
    await session.send(PROMPT)
    inner.session.queue.put_nowait(wire.TurnFinished(outcome="completed"))
    events = session.events()
    assert await anext(events) == wire.TurnFinished(outcome="completed")
    await session.send(PROMPT)
    assert await anext(events) == wire.TurnFinished(outcome="refused", detail=OVER)
    assert inner.session.received == [PROMPT]
