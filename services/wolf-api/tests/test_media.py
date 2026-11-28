import base64
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api.app import create_app
from wolf_api.settings import Settings
from wolf_contracts.engine import Media, ToolResult, UsageReported, Window

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
USAGE = UsageReported(windows={"five_hour": Window(used=0.3)})


def shot(data: bytes = PNG, mime: str = "image/png") -> ToolResult:
    media = Media(mime=mime, size=len(data), data=base64.b64encode(data).decode())
    return ToolResult(call_id="c1", output="Took it.", media=[media])


def frame(client: TestClient, session_id: str) -> dict[str, Any]:
    with client.websocket_connect(f"/sessions/{session_id}/stream") as stream:
        event: dict[str, Any] = stream.receive_json()["event"]
        return event


def test_the_bytes_of_an_image_are_put_away_and_served_by_its_id(
    client: TestClient, engine: FakeEngine
) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()["id"]
    engine.session.queue.put_nowait(shot())
    (kept,) = frame(client, session)["media"]
    assert kept == {
        "mime": "image/png",
        "name": "",
        "size": len(PNG),
        "data": None,
        "id": kept["id"],
    }

    served = client.get(f"/sessions/{session}/media/{kept['id']}")
    assert (served.status_code, served.content) == (200, PNG)
    assert served.headers["content-type"] == "image/png"
    # Whatever the agent fetched is shown, never run as a page of this site.
    assert "sandbox" in served.headers["content-security-policy"]
    assert served.headers["x-content-type-options"] == "nosniff"

    for unknown in ("nope", "../meta.json", "..%2Fmeta.json"):
        assert client.get(f"/sessions/{session}/media/{unknown}").status_code == 404
    other = client.post("/sessions", json={"project": "house"}).json()["id"]
    assert client.get(f"/sessions/{other}/media/{kept['id']}").json()["code"] == "media_not_found"


def test_a_media_that_is_not_bytes_is_dropped(client: TestClient, engine: FakeEngine) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()["id"]
    broken = ToolResult(
        call_id="c1", output="x", media=[Media(mime="image/png", data="not base64!")]
    )
    engine.session.queue.put_nowait(broken)
    assert frame(client, session)["media"] == []


def test_media_survive_a_restart_with_their_session_and_go_with_it(tmp_path: Path) -> None:
    (tmp_path / "projects" / "car").mkdir(parents=True)
    settings = Settings(projects_root=tmp_path / "projects", data_dir=tmp_path / "data")

    def process() -> tuple[TestClient, FakeEngine]:
        engine = FakeEngine(*[USAGE] * 20)
        guarded = GuardedEngine(engine, UsageGuard(limits={"five_hour": 0.8}))
        return TestClient(create_app(guarded, settings)), engine

    first, engine = process()
    with first:
        session = first.post("/sessions", json={"project": "car"}).json()["id"]
        engine.session.queue.put_nowait(shot())
        (kept,) = frame(first, session)["media"]
    on_disk = tmp_path / "data" / "sessions" / session
    assert (on_disk / "media" / kept["id"]).read_bytes() == PNG
    assert "iVBOR" not in (on_disk / "frames.jsonl").read_text()

    second, _ = process()
    with second:
        assert second.get(f"/sessions/{session}/media/{kept['id']}").content == PNG
        second.delete(f"/sessions/{session}")
    assert not on_disk.exists()
