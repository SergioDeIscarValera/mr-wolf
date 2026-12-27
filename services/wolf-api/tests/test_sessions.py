import asyncio
import time
from collections.abc import AsyncIterator
from dataclasses import replace
from pathlib import Path
from unittest.mock import ANY

import pytest
from fastapi.testclient import TestClient

from wolf_agent.engine import Browser, Rewind, SessionSpec
from wolf_agent.fake import FakeEngine, FakeSession
from wolf_agent.persona import TERMINAL, WOLFE
from wolf_api.errors import ApiError
from wolf_api.registry import MemoryRegistry
from wolf_api.sessions import Letter, LiveSession, spec_for
from wolf_api.settings import COAUTHOR, Settings
from wolf_contracts.api import (
    Frame,
    RewindRequest,
    Rewound,
    SessionInfo,
    SessionRequest,
    VersionRequest,
)
from wolf_contracts.engine import (
    PermissionAnswer,
    PermissionRequest,
    Prompt,
    PromptTaken,
    Question,
    QuestionAnswer,
    QuestionRequest,
    SessionStarted,
    TaskFinished,
    TaskStarted,
    Text,
    TurnFinished,
)

PROMPT = Prompt(text="Clean the car.")
# The same prompt as the session keeps and hands it over, under the id it gave it.
ASKED = PROMPT.model_copy(update={"id": ANY})
DONE = TurnFinished(outcome="completed")


def untimed(frame: Frame) -> Frame:
    return frame.model_copy(update={"at": None})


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
    said = [frame async for frame in session.frames()]
    assert [untimed(frame) for frame in said] == [
        Frame(seq=1, event=Text(text="On it.")),
        Frame(seq=2, event=Text(text="Done.")),
        Frame(seq=3, event=DONE),
    ]
    assert [frame.seq async for frame in session.frames(after=2)] == [3]
    # Each one says when it was taken in, in the order it was.
    times = [frame.at or 0 for frame in said]
    assert times == sorted(times) and times[0] > 0


async def test_a_session_is_busy_from_its_prompt_to_the_end_of_the_turn() -> None:
    session, inner = await live()
    await session.send(PROMPT)
    assert session.info.state == "busy"
    inner.queue.put_nowait(DONE)
    frames = session.frames()
    assert untimed(await anext(frames)) == Frame(seq=1, event=ASKED)
    assert untimed(await anext(frames)) == Frame(seq=2, event=DONE)
    assert session.info == SessionInfo(
        id=session.id,
        project="car",
        state="idle",
        title="Clean the car.",
        active_at=session.active_at,
        unread=True,
    )
    assert inner.received == [ASKED]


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


def test_a_session_can_hand_commands_to_a_terminal_unless_the_deployment_has_none(
    tmp_path: Path,
) -> None:
    (tmp_path / "car").mkdir()
    request = SessionRequest(project="car")
    given = spec_for(Settings(projects_root=tmp_path), request)
    assert (given.terminal, given.instructions) == (True, WOLFE + TERMINAL)
    none = spec_for(Settings(projects_root=tmp_path, terminal=False), request)
    assert (none.terminal, none.instructions) == (False, WOLFE)


def test_a_session_signs_its_commits_as_the_deployment_says(tmp_path: Path) -> None:
    (tmp_path / "car").mkdir()
    request = SessionRequest(project="car")
    assert spec_for(Settings(projects_root=tmp_path), request).coauthor == COAUTHOR
    unsigned = Settings(projects_root=tmp_path, coauthor=None)
    assert spec_for(unsigned, request).coauthor is None


def test_a_session_gets_a_browser_and_its_rules_only_when_the_deployment_names_one(
    tmp_path: Path,
) -> None:
    (tmp_path / "car").mkdir()
    request = SessionRequest(project="car")
    plain = spec_for(Settings(projects_root=tmp_path), request)
    assert (plain.browser, plain.instructions) == (None, WOLFE + TERMINAL)
    assert plain.permissions == "auto"
    asking = Settings(projects_root=tmp_path, permissions="ask")
    assert spec_for(asking, request).permissions == "ask"

    named = Settings(
        projects_root=tmp_path, browsers={"laptop": "40cc", "server": "072d"}, browser="server"
    )
    browsing = spec_for(named, request)
    # Asking for none by name, a session gets the one of the deployment.
    assert browsing.browser == Browser("server", "072d")
    assert browsing.instructions.startswith(WOLFE + TERMINAL)
    assert 'Your browser is the one called "server", device id 072d.' in browsing.instructions
    other = spec_for(named, SessionRequest(project="car", browser="laptop"))
    assert other.browser == Browser("laptop", "40cc")
    without = spec_for(named, SessionRequest(project="car", browser=""))
    assert (without.browser, without.instructions) == (None, WOLFE + TERMINAL)
    with pytest.raises(ApiError, match="No browser tablet"):
        spec_for(named, SessionRequest(project="car", browser="tablet"))
    # Turned on with none named: any that is connected, and the first one when one is.
    assert spec_for(Settings(projects_root=tmp_path, browsers={}), request).browser == Browser()
    first = Settings(projects_root=tmp_path, browsers={"laptop": "40cc", "server": "072d"})
    assert spec_for(first, request).browser == Browser("laptop", "40cc")


async def test_an_idle_session_lets_go_of_its_engine_and_takes_it_back_on_a_prompt() -> None:
    engine = FakeEngine()
    session = LiveSession("car", SessionSpec(cwd=Path("/srv/car")), engine.open)
    await session.connect()
    first = engine.session
    first.queue.put_nowait(SessionStarted(session_id="engine-1", engine="fake", model="haiku"))
    frames = session.frames()
    assert (await anext(frames)).seq == 1

    assert not await session.rest(after=3600)
    assert await session.rest(after=0)
    assert session.info.state == "idle"
    assert not await session.rest(after=0)

    await session.send(PROMPT)
    assert engine.session is not first
    assert engine.opened[-1][0].resume == "engine-1"
    # The same reader goes on: the session never closed for it.
    assert untimed(await anext(frames)) == Frame(seq=2, event=ASKED)


async def test_a_session_in_a_turn_is_never_put_to_rest() -> None:
    session, _ = await live()
    await session.send(PROMPT)
    assert not await session.rest(after=0)


BUILD = TaskStarted(task_id="t1", kind="command", description="Build the car.")


async def test_an_engine_with_a_task_running_is_kept_until_the_task_ends() -> None:
    session, inner = await live()
    frames = session.frames()
    await session.send(PROMPT)
    for event in (BUILD, DONE):
        inner.queue.put_nowait(event)
    for _ in range(3):
        await anext(frames)
    assert not await session.rest(after=0)

    inner.queue.put_nowait(TaskFinished(task_id="t1", outcome="completed"))
    await anext(frames)
    assert await session.rest(after=0)


async def test_the_tasks_of_an_engine_that_went_away_do_not_keep_the_next_one() -> None:
    engine = FakeEngine()
    session = LiveSession("car", SessionSpec(cwd=Path("/srv/car")), engine.open)
    await session.connect()
    frames = session.frames()
    await session.send(PROMPT)
    for event in (BUILD, None):
        engine.session.queue.put_nowait(event)
    for _ in range(3):
        await anext(frames)

    await session.send(PROMPT)
    engine.session.queue.put_nowait(DONE)
    for _ in range(2):
        await anext(frames)
    assert await session.rest(after=0)


async def test_the_answer_to_a_question_is_kept_in_the_transcript() -> None:
    session, inner = await live()
    await session.send(PROMPT)
    answer = QuestionAnswer(request_id="q1", answers={"Cans or bottles?": "Cans"})
    await session.send(answer)
    frames = session.frames()
    assert [untimed(await anext(frames)), untimed(await anext(frames))] == [
        Frame(seq=1, event=ASKED),
        Frame(seq=2, event=answer),
    ]
    assert inner.received == [ASKED, answer]


async def test_a_session_changes_what_it_runs_on_between_turns_and_keeps_its_conversation() -> None:
    engine = FakeEngine()
    spec = SessionSpec(cwd=Path("/srv/car"), model="haiku", effort="low")
    session = LiveSession("car", spec, engine.open)
    await session.connect()
    engine.session.queue.put_nowait(
        SessionStarted(session_id="engine-1", engine="fake", model="haiku")
    )
    frames = session.frames()
    await anext(frames)

    await session.change(replace(spec, model="opus", browser=Browser("server", "072d")))
    assert (session.info.model, session.info.effort, session.info.state) == ("opus", "low", "idle")
    assert session.info.browser == "server"
    await session.send(PROMPT)
    started = engine.opened[-1][0]
    assert (started.model, started.effort, started.resume) == ("opus", "low", "engine-1")

    with pytest.raises(ApiError, match="Wait for the turn"):
        await session.change(replace(spec, effort="high"))
    assert session.info.effort == "low"


async def test_a_session_is_named_by_how_its_first_prompt_starts() -> None:
    session, _ = await live()
    unnamed = session.info
    assert unnamed.title is None
    long = "Go through every pull request of this month and tell me which ones touched the API"
    await session.send(Prompt(text=f"\n  {long}\nand be quick about it."))
    title = session.info.title or ""
    assert title == "Go through every pull request of this month and tell me…"
    assert len(title) <= 61


def test_sessions_are_listed_with_the_last_one_touched_first(client: TestClient) -> None:
    first = client.post("/sessions", json={"project": "car"}).json()
    second = client.post("/sessions", json={"project": "house"}).json()
    assert [session["id"] for session in client.get("/sessions").json()] == [
        second["id"],
        first["id"],
    ]
    client.post(f"/sessions/{first['id']}/commands", json={"type": "prompt", "text": "Clean it."})
    listed = client.get("/sessions").json()
    assert [session["id"] for session in listed] == [first["id"], second["id"]]
    assert listed[0]["title"] == "Clean it."


def test_a_session_takes_the_name_a_person_gives_it_even_in_the_middle_of_a_turn(
    client: TestClient, engine: FakeEngine
) -> None:
    opened = client.post("/sessions", json={"project": "car"}).json()
    named = client.patch(f"/sessions/{opened['id']}", json={"title": " The Bonnie situation "})
    assert named.json()["title"] == "The Bonnie situation"

    # Its first prompt no longer names it, and a turn in progress is no obstacle.
    client.post(f"/sessions/{opened['id']}/commands", json={"type": "prompt", "text": "Clean it."})
    assert client.get(f"/sessions/{opened['id']}").json()["title"] == "The Bonnie situation"
    again = client.patch(f"/sessions/{opened['id']}", json={"title": "Chevy Nova"}).json()
    assert (again["title"], again["state"]) == ("Chevy Nova", "busy")
    # A name is not what a session runs on: its engine is the one it had.
    assert len(engine.opened) == 1

    for refused in ("   ", "x" * 61):
        answer = client.patch(f"/sessions/{opened['id']}", json={"title": refused})
        assert answer.status_code == 422
    assert client.get(f"/sessions/{opened['id']}").json()["title"] == "Chevy Nova"


async def test_an_agent_working_with_nobody_asking_is_busy_until_that_turn_ends() -> None:
    session, inner = await live()
    frames = session.frames()
    # A task it left in the background came back to it: no prompt started this.
    inner.queue.put_nowait(Text(text="The render finished."))
    assert untimed(await anext(frames)) == Frame(seq=1, event=Text(text="The render finished."))
    working = session.info.state
    inner.queue.put_nowait(DONE)
    assert untimed(await anext(frames)) == Frame(seq=2, event=DONE)
    assert (working, session.info.state) == ("busy", "idle")


async def queue(session: LiveSession) -> Prompt:
    """Says a prompt during the work, and gives back what the engine was handed."""
    await session.send(Prompt(text="Wax it too."))
    sent = session._session.received[-1]  # type: ignore[union-attr]
    assert isinstance(sent, Prompt)
    return sent


async def test_a_prompt_said_during_a_turn_waits_until_the_agent_takes_it_in() -> None:
    session, inner = await live()
    await session.send(PROMPT)
    sent = await queue(session)
    assert (sent.queued, len(sent.id)) == (True, 36)
    frames = session.frames()
    assert [untimed(await anext(frames)) for _ in range(2)] == [
        Frame(seq=1, event=ASKED),
        Frame(seq=2, event=sent),
    ]
    # The turn it waited behind ends: the agent is idle, but not done with what it was told.
    inner.queue.put_nowait(DONE)
    assert untimed(await anext(frames)) == Frame(seq=3, event=DONE)
    assert (session.state, session.working) == ("idle", True)
    with pytest.raises(ApiError, match="Wait for the turn"):
        await session.change(SessionSpec(cwd=Path("/srv/car"), model="opus"))
    assert not await session.rest(after=0, quiet=False)
    # A prompt said now waits behind that one.
    assert (await queue(session)).queued
    inner.queue.put_nowait(PromptTaken(prompt_id=sent.id))
    await anext(frames)
    assert untimed(await anext(frames)) == Frame(seq=5, event=PromptTaken(prompt_id=sent.id))
    assert session.state == "busy"


async def test_the_echo_of_a_prompt_that_started_its_own_turn_is_not_kept() -> None:
    session, inner = await live()
    await session.send(PROMPT)
    for event in (PromptTaken(prompt_id="its-own"), DONE):
        inner.queue.put_nowait(event)
    frames = session.frames()
    assert [untimed(await anext(frames)) for _ in range(2)] == [
        Frame(seq=1, event=ASKED),
        Frame(seq=2, event=DONE),
    ]


async def test_an_engine_that_goes_away_drops_the_prompts_that_waited_for_it() -> None:
    session, inner = await live()
    await session.send(PROMPT)
    sent = await queue(session)
    inner.queue.put_nowait(None)
    frames = session.frames(after=2)
    ended = TurnFinished(
        outcome="failed", detail="The agent stopped before it finished.", dropped=[sent.id]
    )
    assert untimed(await anext(frames)) == Frame(seq=3, event=ended)
    assert (session.state, session.working) == ("idle", False)


async def test_a_restart_drops_the_prompts_that_waited_and_were_never_taken_in() -> None:
    told = [PROMPT, Prompt(text="Wax it.", id="q1", queued=True), PromptTaken(prompt_id="q1")]
    said = [*told, DONE, Prompt(text="Dry it.", id="q2", queued=True)]
    frames = [Frame(seq=seq, event=event) for seq, event in enumerate(said, 1)]
    session = LiveSession(
        "car", SessionSpec(cwd=Path("/srv/car")), FakeEngine().open, frames=frames
    )
    await session.interrupted()
    ended = TurnFinished(
        outcome="failed", detail="The API restarted during this turn.", dropped=["q2"]
    )
    assert untimed(await anext(session.frames(after=5))) == Frame(seq=6, event=ended)


async def test_a_session_whose_engine_goes_away_ends_its_turn_and_takes_another() -> None:
    engine = FakeEngine()
    session = LiveSession("car", SessionSpec(cwd=Path("/srv/car")), engine.open)
    await session.connect()
    gone = engine.session
    gone.queue.put_nowait(SessionStarted(session_id="engine-1", engine="fake", model="haiku"))
    await session.send(PROMPT)
    frames = session.frames()
    assert [(await anext(frames)).seq for _ in range(2)] == [1, 2]

    # The process dies in the middle of the turn, without being closed.
    gone.queue.put_nowait(None)
    ended = (await anext(frames)).event
    assert isinstance(ended, TurnFinished) and ended.outcome == "failed"
    assert session.info.state == "idle"

    await session.send(PROMPT)
    assert engine.session is not gone
    assert engine.opened[-1][0].resume == "engine-1"


async def test_an_engine_that_dies_at_rest_fails_no_turn() -> None:
    """A deploy ends the agents before the API: the ones at rest left nothing halfway."""
    session, inner = await live()
    heard: list[object] = []
    session.hearing = lambda _, entry: heard.append(entry)
    await session.send(PROMPT)
    died = TurnFinished(outcome="failed", detail="Command failed with exit code 143")
    for event in (DONE, died, None):
        inner.queue.put_nowait(event)
    await session.close()
    assert heard == [ASKED, DONE]


def marks(session: LiveSession) -> tuple[bool, bool]:
    return session.info.unread, session.info.waiting


async def test_a_session_holds_something_unread_until_a_person_is_shown_it() -> None:
    session, inner = await live()
    assert marks(session) == (False, False)
    frames = session.frames()
    inner.queue.put_nowait(Text(text="The render finished."))
    shown = await anext(frames)
    assert marks(session) == (True, False)
    session.read(shown.seq)
    assert marks(session) == (False, False)
    inner.queue.put_nowait(DONE)
    await anext(frames)
    # Reading never goes backwards.
    session.read(1)
    assert marks(session) == (True, False)


async def test_a_session_waits_while_a_request_of_its_agent_has_no_answer() -> None:
    session, inner = await live()
    frames = session.frames()
    await session.send(PROMPT)
    inner.queue.put_nowait(PermissionRequest(request_id="r1", tool="Bash", input={}))
    question = Question(question="Cans or bottles?")
    inner.queue.put_nowait(QuestionRequest(request_id="q1", questions=[question]))
    assert [(await anext(frames)).seq for _ in range(3)] == [1, 2, 3]
    assert marks(session) == (True, True)
    await session.send(PermissionAnswer(request_id="r1", allow=True))
    assert marks(session) == (True, True)
    await session.send(QuestionAnswer(request_id="q1", answers={"Cans or bottles?": "Cans"}))
    assert marks(session) == (True, False)

    inner.queue.put_nowait(PermissionRequest(request_id="r2", tool="Bash", input={}))
    # The answer to the question is part of the transcript too.
    assert [(await anext(frames)).seq for _ in range(2)] == [4, 5]
    assert marks(session) == (True, True)
    # A turn that is stopped leaves nothing waiting.
    inner.queue.put_nowait(TurnFinished(outcome="cancelled"))
    assert (await anext(frames)).seq == 6
    assert marks(session) == (True, False)


async def test_a_session_being_closed_reads_no_message_that_arrives_meanwhile() -> None:
    """The API stops while a turn runs: the agents die with it, and what the other sessions
    say about that arrives while this one is on its way out."""
    session, inner = await live()
    other, _ = await live()
    await session.send(PROMPT)
    refused: list[ApiError] = []

    async def stopped() -> None:
        try:
            await session.deliver(Letter(text="Its turn was failed.", sender=other, answers="Ok?"))
        except ApiError as error:
            refused.append(error)
        inner.queue.put_nowait(TurnFinished(outcome="failed", detail="Terminated"))
        inner.queue.put_nowait(None)

    inner.close = stopped  # type: ignore[method-assign]
    await session.close()
    await other.close()
    assert session.state == "closed"
    assert inner.received == [ASKED]
    assert [error.problem.code for error in refused] == ["session_closed"]


async def test_a_sub_agent_left_working_after_the_turn_does_not_make_its_session_busy() -> None:
    session, inner = await live()
    frames = session.frames()
    await session.send(PROMPT)
    inner.queue.put_nowait(DONE)
    inner.queue.put_nowait(Text(text="Counting the files.", parent="c2"))
    inner.queue.put_nowait(TaskFinished(task_id="a1", outcome="completed", summary="Two files."))
    for _ in range(4):
        await anext(frames)
    assert session.info.state == "idle"


async def test_a_session_says_what_it_left_running_goes_on_once_its_turn_is_over() -> None:
    session, inner = await live()
    frames, told = session.frames(), []
    session.changed = lambda: told.append(session.info.background)
    await session.send(PROMPT)
    for event in (BUILD, DONE, TaskFinished(task_id="t1", outcome="completed")):
        inner.queue.put_nowait(event)
    for _ in range(4):
        await anext(frames)
    # During the turn it is busy, which says enough: whoever listens is not told of each task.
    assert told == [False, True, False]


async def test_an_engine_that_goes_away_at_rest_leaves_nothing_in_the_background() -> None:
    session, inner = await live()
    frames = session.frames()
    await session.send(PROMPT)
    for event in (BUILD, DONE):
        inner.queue.put_nowait(event)
    for _ in range(3):
        await anext(frames)
    assert session.info.background
    told = asyncio.Event()
    session.changed = told.set
    inner.queue.put_nowait(None)
    await told.wait()
    assert not session.info.background


def test_an_archived_session_rests_until_a_person_writes_to_it(
    client: TestClient, engine: FakeEngine
) -> None:
    opened = client.post("/sessions", json={"project": "car"}).json()["id"]
    marked = client.patch(f"/sessions/{opened}", json={"archived": True}).json()
    assert (marked["archived"], marked["state"]) == (True, "idle")

    client.post(f"/sessions/{opened}/commands", json={"type": "prompt", "text": "Clean it."})
    assert len(engine.opened) == 2
    assert client.get(f"/sessions/{opened}").json()["archived"] is False


class SlowEngine(FakeEngine):
    """An engine that takes its time to start, as a real one does."""

    async def open(self, spec: SessionSpec) -> FakeSession:
        await asyncio.sleep(0.02)
        return await super().open(spec)


async def test_a_session_woken_while_a_person_writes_takes_the_prompt_on_that_engine() -> None:
    engine = SlowEngine()
    session = LiveSession("car", SessionSpec(cwd=Path("/srv/car")), engine.open)
    await asyncio.gather(session.wake(), session.wake())
    assert len(engine.opened) == 1

    await asyncio.gather(session.wake(), session.send(PROMPT))
    assert len(engine.opened) == 1
    assert engine.session.received == [ASKED]


async def test_a_woken_session_counts_as_touched_when_its_engine_starts() -> None:
    session, _ = await live()
    await asyncio.sleep(0.1)
    await session.wake()
    assert not await session.rest(after=0.05)


async def test_settings_changed_while_an_engine_starts_are_the_ones_the_prompt_runs_on() -> None:
    engine = SlowEngine()
    session = LiveSession("car", SessionSpec(cwd=Path("/srv/car")), engine.open)
    await asyncio.gather(
        session.wake(), session.change(SessionSpec(cwd=Path("/srv/car"), model="opus"))
    )
    await session.send(PROMPT)
    assert engine.opened[-1][0].model == "opus"
    assert engine.session.received == [ASKED]


async def test_a_closed_session_is_not_woken() -> None:
    engine = FakeEngine()
    session = LiveSession("car", SessionSpec(cwd=Path("/srv/car")), engine.open)
    await session.close()
    await session.wake()
    assert engine.opened == []


def test_a_person_writing_to_a_session_that_rests_wakes_its_engine(
    client: TestClient, engine: FakeEngine
) -> None:
    opened = client.post("/sessions", json={"project": "car"}).json()["id"]
    held = client.app.state.context.registry.get(opened)  # type: ignore[attr-defined]
    client.patch(f"/sessions/{opened}", json={"archived": True})
    for _ in range(200):
        if held._session is None:
            break
        time.sleep(0.01)
    assert held._session is None
    assert client.post(f"/sessions/{opened}/wake").status_code == 202
    assert len(engine.opened) == 2
    assert client.post("/sessions/nope/wake").status_code == 404


async def ends(engine: FakeEngine, session: LiveSession, started: str, seq: int) -> None:
    """The engine starts as `started` and ends the turn, at frame `seq`."""
    for event in (SessionStarted(session_id=started, engine="fake", model="haiku"), DONE):
        engine.session.queue.put_nowait(event)
    assert (await anext(session.frames(after=seq - 1))).event == DONE


async def turn(engine: FakeEngine, session: LiveSession, text: str, started: str) -> str:
    """The first turn, on the engine session `started`: the id its prompt was given."""
    await session.send(Prompt(text=text))
    await ends(engine, session, started, 3)
    sent = engine.session.received[-1]
    assert isinstance(sent, Prompt)
    return sent.id


async def test_a_prompt_said_again_takes_the_conversation_up_from_before_it() -> None:
    engine = FakeEngine()
    session = LiveSession("car", SessionSpec(cwd=Path("/srv/car")), engine.open)
    first = await turn(engine, session, "Clean the car.", "engine-1")
    await session.rewind(RewindRequest(prompt_id=first, text="Clean the van.", files=True))
    # Another engine, which starts from before the prompt.
    assert len(engine.opened) == 2
    spec = engine.opened[-1][0]
    assert (spec.resume, spec.rewind) == ("engine-1", Rewind(first, files=True))
    frames = session.frames(after=3)
    assert [untimed(await anext(frames)) for _ in range(2)] == [
        Frame(seq=4, event=Rewound(prompt_id=first, left="engine-1", files=True)),
        Frame(
            seq=5,
            event=Prompt(text="Clean the van.", author="admin").model_copy(update={"id": ANY}),
        ),
    ]
    assert session.state == "busy"
    with pytest.raises(ApiError, match="Wait for the turn"):
        await session.rewind(RewindRequest(prompt_id=first, text="Clean the bike."))


async def test_a_version_left_comes_back_on_the_engine_session_that_holds_it() -> None:
    engine = FakeEngine()
    session = LiveSession("car", SessionSpec(cwd=Path("/srv/car")), engine.open)
    first = await turn(engine, session, "Clean the car.", "engine-1")
    await session.rewind(RewindRequest(prompt_id=first, text="Clean the van."))
    await ends(engine, session, "engine-2", 7)
    again = engine.session.received[-1]
    assert isinstance(again, Prompt)

    with pytest.raises(ApiError, match="No version"):
        await session.show(VersionRequest(prompt_id="never", instead=again.id))
    await session.show(VersionRequest(prompt_id=first, instead=again.id))
    back = Rewound(prompt_id=again.id, left="engine-2", restored=first, resumes="engine-1")
    assert untimed(await anext(session.frames(after=7))) == Frame(seq=8, event=back)
    await session.send(PROMPT)
    assert engine.opened[-1][0].resume == "engine-1"

    # Going back again, the engine hears of every conversation left, the first left first: one of
    # them may hold the only copy of a file.
    await ends(engine, session, "engine-1", 11)
    await session.rewind(RewindRequest(prompt_id=first, text="Clean the bus.", files=True))
    earlier = ("engine-1", "engine-2")
    assert engine.opened[-1][0].rewind == Rewind(first, files=True, earlier=earlier)

    # Brought back from its transcript, it goes on in the version shown.
    frames = [frame async for frame in _upto(session, 9)]
    kept = LiveSession("car", SessionSpec(cwd=Path("/srv/car")), engine.open, frames=frames)
    await kept.send(PROMPT)
    assert engine.opened[-1][0].resume == "engine-1"


async def _upto(session: LiveSession, last: int) -> AsyncIterator[Frame]:
    async for frame in session.frames():
        yield frame
        if frame.seq == last:
            return
