"""What the agent of a call can do."""

import asyncio
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from wolf_agent.engine import ToolError
from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api.app import create_app
from wolf_api.calls.desk import SessionsDesk
from wolf_api.calls.line import Line
from wolf_api.settings import Settings
from wolf_contracts.engine import (
    ADMIN,
    PermissionRequest,
    Prompt,
    Text,
    TurnFinished,
    UsageReported,
    Window,
)

USAGE = UsageReported(windows={"five_hour": Window(used=0.3)})
type Use = Callable[..., str]


@pytest.fixture
def engine() -> FakeEngine:
    return FakeEngine(*[USAGE] * 20)


@pytest.fixture
def client(engine: FakeEngine, tmp_path: Path) -> Iterator[TestClient]:
    for name in ("car", "the-bonnie"):
        (tmp_path / name).mkdir()
    app = create_app(
        GuardedEngine(engine, UsageGuard(limits={"five_hour": 0.8})),
        Settings(projects_root=tmp_path, limits={"five_hour": 0.8}),
    )
    with TestClient(app) as running:
        yield running


def desk_of(client: TestClient, project: str | None = "car") -> SessionsDesk:
    context: Any = client.app.state.context  # type: ignore[attr-defined]
    return SessionsDesk(context, Line("c1"), ADMIN, project)


def using(client: TestClient, desk: SessionsDesk) -> Use:
    tools = {tool.name: tool for tool in desk.tools()}

    def use(name: str, **asked: str) -> str:
        assert client.portal is not None
        assert set(asked) == set(tools[name].takes)
        return client.portal.call(tools[name].run, asked)

    return use


def test_a_session_starts_only_once_the_person_said_yes(
    client: TestClient, engine: FakeEngine
) -> None:
    desk = desk_of(client)
    use = using(client, desk)
    use("propose_session", project="The Bonnie", task="Clean it.")
    with pytest.raises(ToolError, match="not answered"):
        use("confirm")
    assert client.get("/sessions").json() == []

    desk.answered()
    assert use("confirm") == "The session “Clean it.” in the-bonnie is at work."
    (session,) = client.get("/sessions").json()
    assert (session["project"], session["title"], session["state"]) == (
        "the-bonnie",
        "Clean it.",
        "busy",
    )
    (prompt,) = engine.session.received
    assert isinstance(prompt, Prompt)
    assert prompt.text.startswith("[Asked aloud, in a call") and prompt.text.endswith("Clean it.")
    with pytest.raises(ToolError, match="Nothing is proposed"):
        use("confirm")


async def test_nothing_is_done_before_the_person_is_done_speaking() -> None:
    context: Any = None
    desk = SessionsDesk(context, Line("c1"), ADMIN, "car")
    hang_up = next(tool for tool in desk.tools() if tool.name == "hang_up")
    desk.sure.clear()
    leaving = asyncio.ensure_future(hang_up.run({}))
    await asyncio.sleep(0)
    assert not desk.leaving
    desk.sure.set()
    await leaving
    assert desk.leaving


def test_a_message_goes_to_the_session_named_aloud(client: TestClient, engine: FakeEngine) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()
    client.patch(f"/sessions/{session['id']}", json={"title": "Chevy Nova"})
    desk = desk_of(client)
    use = using(client, desk)
    with pytest.raises(ToolError, match="Chevy Nova"):
        use("propose_message", session="Ford", message="Stop.")
    use("propose_message", session="chevy", message="Stop.")
    desk.answered()
    use("confirm")
    assert engine.session.received[-1].text.endswith("Stop.")  # type: ignore[union-attr]


def test_what_a_session_said_is_told_from_its_end(client: TestClient, engine: FakeEngine) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()
    client.post(f"/sessions/{session['id']}/commands", json={"type": "prompt", "text": "Clean it."})
    engine.session.queue.put_nowait(Text(text="The seats are done."))
    client.get("/health")
    told = using(client, desk_of(client))("read_session", session="clean")
    assert "“Clean it.” in car is at work" in told
    assert "It works with the model that is the default at medium effort." in told
    assert "It last said: The seats are done." in told


def test_nothing_of_the_projects_of_others_is_reached(client: TestClient) -> None:
    context: Any = client.app.state.context  # type: ignore[attr-defined]
    assert SessionsDesk(context, Line("c1"), "a-stranger", None).reached() == {}


def test_the_note_of_each_turn_holds_what_matters_now(client: TestClient) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()
    client.post(f"/sessions/{session['id']}/commands", json={"type": "prompt", "text": "Clean it."})
    assert client.portal is not None
    note = client.portal.call(desk_of(client).look)
    for told in ("Server: processor", "five hour 30%", "“Clean it.” in car at work"):
        assert told in note
    assert client.portal.call(desk_of(client, "the-bonnie").look).endswith("at rest.")


def test_only_what_the_call_is_about_is_news(client: TestClient) -> None:
    client.post("/sessions", json={"project": "car"})
    (session,) = client.app.state.context.registry.all()  # type: ignore[attr-defined]
    here, elsewhere, general = (desk_of(client, name) for name in ("car", "the-bonnie", None))
    done = TurnFinished(outcome="completed")
    for desk in (here, elsewhere, general):
        assert desk.overhears(session, Text(text="It is clean.")) is None
    assert here.overhears(session, done) == (
        "The session “untitled” in car is done. It said: It is clean."
    )
    assert general.overhears(session, done)
    assert elsewhere.overhears(session, done) is None
    asks = PermissionRequest(request_id="r", tool="Bash", input={})
    assert "waits for an answer" in (here.overhears(session, asks) or "")
    assert here.overhears(session, TurnFinished(outcome="cancelled")) is None
