import json
import tempfile
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from wolf_agent.engine import EngineError, SessionSpec
from wolf_agent.fake import FakeEngine, FakeSession
from wolf_agent.guarded import GuardedEngine
from wolf_agent.persona import TEMPORARY
from wolf_agent.usage import UsageGuard
from wolf_api import closing, workspaces
from wolf_api.app import create_app
from wolf_api.settings import Settings
from wolf_api.workspaces import Workspaces
from wolf_contracts.engine import (
    JobOrder,
    JobReply,
    PeersAnswer,
    PeersRequest,
    PermissionRequest,
    Prompt,
    SessionStarted,
    TurnFinished,
    UsageReported,
    Window,
)

USAGE = UsageReported(windows={"five_hour": Window(used=0.3)})
PROMPT = {"type": "prompt", "text": "Name a boat."}


@pytest.fixture(autouse=True)
def temporary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Where this machine keeps what is temporary: here, a place the test can look into."""
    root = tmp_path / "tmp"
    root.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(root))
    monkeypatch.setattr(workspaces, "ROOT", root)
    return root


def process(root: Path, engine: FakeEngine | None = None) -> tuple[TestClient, FakeEngine]:
    """One life of the API over the same projects and the same data."""
    (root / "projects" / "car").mkdir(parents=True, exist_ok=True)
    settings = Settings(projects_root=root / "projects", data_dir=root / "data", model="haiku")
    engine = engine or FakeEngine(*[USAGE] * 20)
    guarded = GuardedEngine(engine, UsageGuard(limits={"five_hour": 0.8}))
    return TestClient(create_app(guarded, settings)), engine


def opened(client: TestClient) -> dict[str, Any]:
    made = client.post("/sessions", json={"project": None})
    assert made.status_code == 201, made.text
    return dict(made.json())


def received(client: TestClient, session: FakeSession, kind: type) -> Any:
    for _ in range(300):
        for command in session.received:
            if isinstance(command, kind):
                return command
        # The server of the test runs in a thread of its own: a request is what wakes it.
        client.get("/health")
    raise AssertionError(f"no {kind.__name__} in {session.received}")


def chats(temporary: Path) -> list[Path]:
    return list(temporary.glob("wolf-chat-*"))


def test_a_temporary_chat_works_in_an_empty_directory_erased_when_it_closes(
    tmp_path: Path, temporary: Path
) -> None:
    client, engine = process(tmp_path)
    with client:
        first, second = opened(client), opened(client)
        assert first["project"] is None
        (cwd, other) = (spec.cwd for spec, _ in engine.opened)
        assert cwd != other and cwd.parent == temporary and list(cwd.iterdir()) == []
        assert cwd.stat().st_mode & 0o777 == 0o700
        assert engine.opened[0][0].instructions.endswith(TEMPORARY)
        client.post(f"/sessions/{first['id']}/commands", json=PROMPT)
        client.post(f"/sessions/{first['id']}/media?name=boat.txt", content=b"a boat")
        (cwd / "names").mkdir()
        (cwd / "names" / "list.txt").write_text("Nautilus")
        # Nothing of it is ever among the sessions kept on disk.
        assert not list((tmp_path / "data").rglob(f"*{first['id']}*"))

        assert client.delete(f"/sessions/{first['id']}").status_code == 204
        assert (engine.forgotten, chats(temporary)) == ([cwd], [other])
        assert [session["id"] for session in client.get("/sessions").json()] == [second["id"]]


def test_no_temporary_chat_comes_back_after_a_restart(tmp_path: Path, temporary: Path) -> None:
    first, engine = process(tmp_path)
    with first:
        kept = first.post("/sessions", json={"project": "car"}).json()["id"]
        opened(first)
    assert (engine.forgotten, chats(temporary)) == ([engine.opened[1][0].cwd], [])

    second, _ = process(tmp_path)
    with second:
        assert [session["id"] for session in second.get("/sessions").json()] == [kept]


def test_what_a_process_that_died_left_is_erased_by_the_next(
    tmp_path: Path, temporary: Path
) -> None:
    left = Workspaces(FakeEngine(), tmp_path / "data" / "temporary.json").make()
    (left / "list.txt").write_text("Nautilus")
    client, engine = process(tmp_path)
    with client:
        assert (engine.forgotten, chats(temporary)) == ([left], [])
        assert json.loads((tmp_path / "data" / "temporary.json").read_text()) == []


def test_a_chat_nobody_came_back_to_is_erased_unless_it_still_works(
    tmp_path: Path, temporary: Path
) -> None:
    client, engine = process(tmp_path)
    with client:
        assert client.portal is not None
        context = client.app.state.context  # type: ignore[attr-defined]
        kept = client.post("/sessions", json={"project": "car"}).json()["id"]
        chat = opened(client)["id"]
        client.post(f"/sessions/{chat}/commands", json=PROMPT)

        def left() -> list[str]:
            assert client.portal is not None
            client.portal.call(closing.close_abandoned, context, 0)
            return [session["id"] for session in client.get("/sessions").json()]

        assert set(left()) == {kept, chat}
        engine.session.queue.put_nowait(TurnFinished(outcome="completed"))
        while client.get(f"/sessions/{chat}").json()["state"] == "busy":
            pass
        client.portal.call(closing.close_abandoned, context)
        with client.websocket_connect(f"/sessions/{chat}/stream") as stream:
            stream.receive_json()
            assert set(left()) == {kept, chat}
        while context.registry.get(chat).readers:
            client.get("/health")
        assert (left(), chats(temporary)) == ([kept], [])


@pytest.mark.parametrize(("code", "ends"), [(1001, True), (1006, False)])
def test_a_temporary_chat_ends_with_its_page_and_not_with_its_connection(
    tmp_path: Path, temporary: Path, code: int, ends: bool
) -> None:
    client, _ = process(tmp_path)
    with client:
        kept = client.post("/sessions", json={"project": "car"}).json()["id"]
        chat = opened(client)["id"]
        with client.websocket_connect(f"/sessions/{kept}/stream?batch=true") as stream:
            stream.receive_json()
            stream.close(code)
        with client.websocket_connect(f"/sessions/{chat}/stream?batch=true") as stream:
            stream.receive_json()
            stream.close(code)
            # The client of the test cancels what is still under way once this block ends.
            for _ in range(100):
                if not chats(temporary):
                    break
                client.get("/health")
        left = {session["id"] for session in client.get("/sessions").json()}
        assert left == ({kept} if ends else {kept, chat})
        assert bool(chats(temporary)) is not ends


def test_a_chat_that_waits_for_an_answer_is_not_at_work(tmp_path: Path) -> None:
    client, engine = process(tmp_path)
    with client:
        assert client.portal is not None
        chat = opened(client)["id"]
        client.post(f"/sessions/{chat}/commands", json=PROMPT)
        engine.session.queue.put_nowait(PermissionRequest(request_id="r1", tool="Bash", input={}))
        while not client.get(f"/sessions/{chat}").json()["waiting"]:
            pass
        context = client.app.state.context  # type: ignore[attr-defined]
        client.portal.call(closing.close_abandoned, context, 0)
        assert client.get("/sessions").json() == []


class Broken(FakeEngine):
    async def open(self, spec: SessionSpec) -> FakeSession:
        raise EngineError("Not logged in.")


def test_a_chat_that_cannot_start_leaves_no_directory(tmp_path: Path, temporary: Path) -> None:
    client, _ = process(tmp_path, Broken())
    with client:
        assert client.post("/sessions", json={"project": None}).status_code >= 400
        assert client.get("/sessions").json() == []
        assert chats(temporary) == []


def test_a_temporary_chat_changes_model_where_it_is(tmp_path: Path) -> None:
    client, engine = process(tmp_path)
    with client:
        chat = opened(client)["id"]
        client.post(f"/sessions/{chat}/commands", json=PROMPT)
        received(client, engine.session, Prompt)
        engine.session.queue.put_nowait(SessionStarted(session_id="e1", engine="fake", model="x"))
        engine.session.queue.put_nowait(TurnFinished(outcome="completed"))
        while client.get(f"/sessions/{chat}").json()["state"] == "busy":
            pass
        changed = client.patch(f"/sessions/{chat}", json={"model": "opus"})
        assert (changed.status_code, changed.json()["project"]) == (200, None)

        client.post(f"/sessions/{chat}/commands", json=PROMPT)
        (before, _), (after, _) = engine.opened
        assert (after.cwd, after.model, after.resume) == (before.cwd, "opus", "e1")
        assert after.instructions == before.instructions


def test_a_temporary_chat_has_no_project_for_a_job_and_the_others_know_what_it_is(
    tmp_path: Path,
) -> None:
    client, engine = process(tmp_path)
    with client:
        chat = opened(client)["id"]
        order = JobOrder(
            request_id="j1", action="create", name="Morning", prompt="Go.", schedule="0 9 * * *"
        )
        engine.session.queue.put_nowait(order)
        reply = received(client, engine.session, JobReply)
        assert reply.failed and "no project" in reply.text
        assert client.get("/jobs").json() == []

        client.post("/sessions", json={"project": "car"})
        engine.session.queue.put_nowait(PeersRequest(request_id="p1"))
        (peer,) = received(client, engine.session, PeersAnswer).peers
        assert (peer.id, peer.project) == (chat, None)
