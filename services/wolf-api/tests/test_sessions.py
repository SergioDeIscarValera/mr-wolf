from pathlib import Path

import pytest

from wolf_agent.engine import SessionSpec
from wolf_agent.fake import FakeEngine, FakeSession
from wolf_api.errors import ApiError
from wolf_api.registry import MemoryRegistry
from wolf_api.sessions import LiveSession
from wolf_contracts.api import Frame, SessionInfo
from wolf_contracts.engine import Prompt, Text, TurnFinished

PROMPT = Prompt(text="Clean the car.")
DONE = TurnFinished(outcome="completed")


async def live() -> tuple[LiveSession, FakeSession]:
    engine = FakeEngine()
    session = LiveSession("car", SessionSpec(cwd=Path("/srv/car")), engine.open)
    await session.connect()
    return session, engine.session


async def test_events_are_numbered_and_a_reader_resumes_after_the_last_it_saw() -> None:
    session, inner = await live()
    for event in (Text(text="On it."), Text(text="Done."), DONE):
        inner.queue.put_nowait(event)
    await session.close()
    assert [frame async for frame in session.frames()] == [
        Frame(seq=1, event=Text(text="On it.")),
        Frame(seq=2, event=Text(text="Done.")),
        Frame(seq=3, event=DONE),
    ]
    assert [frame.seq async for frame in session.frames(after=2)] == [3]


async def test_a_session_is_busy_from_its_prompt_to_the_end_of_the_turn() -> None:
    session, inner = await live()
    await session.send(PROMPT)
    assert session.info.state == "busy"
    with pytest.raises(ApiError, match="already running"):
        await session.send(PROMPT)
    inner.queue.put_nowait(DONE)
    frames = session.frames()
    assert await anext(frames) == Frame(seq=1, event=PROMPT)
    assert await anext(frames) == Frame(seq=2, event=DONE)
    assert session.info == SessionInfo(id=session.id, project="car", state="idle")
    assert inner.received == [PROMPT]


async def test_a_closed_session_ends_its_readers_and_takes_no_command() -> None:
    session, _ = await live()
    await session.close()
    assert [frame async for frame in session.frames()] == []
    with pytest.raises(ApiError, match="closed"):
        await session.send(PROMPT)


async def test_the_registry_keeps_sessions_until_they_are_removed() -> None:
    registry = MemoryRegistry()
    session, _ = await live()
    registry.add(session)
    assert registry.all() == [registry.get(session.id)] == [session]
    assert registry.remove(session.id) is session
    with pytest.raises(ApiError, match="No session"):
        registry.get(session.id)
    await session.close()
