import asyncio
from collections.abc import AsyncIterator
from pathlib import Path

from wolf_agent.engine import CallSpec, Session, SessionSpec
from wolf_agent.fake import FakeEngine, Reading
from wolf_agent.guarded import GuardedEngine, GuardedSession
from wolf_agent.usage import UsageGuard
from wolf_contracts import engine as wire

SPEC = SessionSpec(cwd=Path("/srv/project"))
PROMPT = wire.Prompt(text="Clean the car.")
OVER = "The five_hour window is at 90% and its limit is 80%."


def usage(five_hour: float) -> wire.UsageReported:
    return wire.UsageReported(windows={"five_hour": wire.Window(used=five_hour, resets_at=0)})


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


async def test_a_call_knows_the_usage_before_anything_is_said_in_it() -> None:
    inner = FakeEngine(usage(0.9))
    engine = GuardedEngine(inner, UsageGuard(limits={"five_hour": 0.8}))
    call = await engine.call(CallSpec(cwd=Path("/srv/project"), instructions=""))
    await asyncio.sleep(0.01)
    assert engine.guard.last == usage(0.9)
    await call.send(PROMPT)
    assert await anext(call.events()) == wire.TurnFinished(outcome="refused", detail=OVER)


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


async def test_a_prompt_gets_a_new_reading_only_once_the_last_one_is_old() -> None:
    now = [0.0]
    inner = FakeEngine(usage(0.5), usage(0.9))
    guard = UsageGuard(limits={"five_hour": 0.8}, clock=lambda: now[0])
    session = await GuardedEngine(inner, guard).open(SPEC)
    events = session.events()

    for moment in (0.0, 20.0):
        # The second prompt comes too soon to be worth a new measurement: it starts a process.
        now[0] = moment
        await session.send(PROMPT)
        inner.session.queue.put_nowait(wire.TurnFinished(outcome="completed"))
        assert await anext(events) == wire.TurnFinished(outcome="completed")
    assert len(inner.readings) == 1

    now[0] = 60.0
    await session.send(PROMPT)
    assert await anext(events) == wire.TurnFinished(outcome="refused", detail=OVER)
    assert inner.session.received == [PROMPT, PROMPT]
