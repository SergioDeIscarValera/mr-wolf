import base64
from pathlib import Path
from typing import Any
from unittest.mock import ANY

from fastapi.testclient import TestClient

from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api.app import create_app
from wolf_api.settings import Settings
from wolf_contracts.engine import Media, MediaShared, ToolResult, UsageReported, Window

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


def test_a_file_is_attached_to_a_prompt_and_reaches_the_engine_with_its_bytes(
    client: TestClient, engine: FakeEngine
) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()["id"]
    taken = client.post(
        f"/sessions/{session}/media?name=dent.png",
        content=PNG,
        headers={"content-type": "image/png"},
    )
    attached = taken.json()
    assert (taken.status_code, attached) == (
        201,
        {
            "mime": "image/png",
            "name": "dent.png",
            "size": len(PNG),
            "data": None,
            "id": attached["id"],
        },
    )

    prompt = {
        "type": "prompt",
        "text": "Can this be fixed?",
        "media": [{"mime": "", "id": attached["id"]}],
    }
    assert client.post(f"/sessions/{session}/commands", json=prompt).status_code == 202
    # The transcript holds the file by id and by what it is, whatever the request said it was.
    assert frame(client, session) == prompt | {
        "media": [attached],
        "sender": "",
        "job": False,
        "restart": False,
        "id": ANY,
        "queued": False,
        "author": "admin",
    }
    (sent,) = engine.session.received
    assert sent.media == [  # type: ignore[union-attr]
        Media(
            mime="image/png",
            name="dent.png",
            size=len(PNG),
            id=attached["id"],
            data=base64.b64encode(PNG).decode(),
        )
    ]
    assert client.get(f"/sessions/{session}/media/{attached['id']}").content == PNG


def test_a_prompt_cannot_attach_what_its_session_does_not_hold(
    client: TestClient, engine: FakeEngine
) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()["id"]
    other = client.post("/sessions", json={"project": "house"}).json()["id"]
    theirs = client.post(f"/sessions/{other}/media", content=PNG).json()["id"]
    prompt = {"type": "prompt", "text": "Look.", "media": [{"mime": "image/png", "id": theirs}]}
    refused = client.post(f"/sessions/{session}/commands", json=prompt)
    assert (refused.status_code, refused.json()["code"]) == (404, "media_not_found")
    assert client.get(f"/sessions/{session}").json()["state"] == "idle"
    assert client.post(f"/sessions/{session}/media", content=b"").status_code == 422


def test_a_file_the_agent_hands_over_is_kept_like_any_other(
    client: TestClient, engine: FakeEngine
) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()["id"]
    pdf = Media(mime="application/pdf", name="invoice.pdf", data=base64.b64encode(b"%PDF").decode())
    engine.session.queue.put_nowait(MediaShared(media=[pdf], note="The invoice."))
    shared = frame(client, session)
    (kept,) = shared["media"]
    assert (shared["type"], shared["note"], kept["data"], kept["size"]) == (
        "media",
        "The invoice.",
        None,
        4,
    )
    served = client.get(f"/sessions/{session}/media/{kept['id']}")
    assert (served.content, served.headers["content-type"]) == (b"%PDF", "application/pdf")
    assert "invoice.pdf" in served.headers["content-disposition"]


def test_a_film_is_served_in_the_parts_a_player_asks_for(
    client: TestClient, engine: FakeEngine
) -> None:
    film = bytes(range(256)) * 64
    session = client.post("/sessions", json={"project": "car"}).json()["id"]
    engine.session.queue.put_nowait(shot(film, "video/mp4"))
    (kept,) = frame(client, session)["media"]
    url = f"/sessions/{session}/media/{kept['id']}"

    assert client.get(url).headers["accept-ranges"] == "bytes"
    part = client.get(url, headers={"range": "bytes=1000-1999"})
    assert (part.status_code, part.content) == (206, film[1000:2000])
    assert part.headers["content-range"] == f"bytes 1000-1999/{len(film)}"
    assert "sandbox" in part.headers["content-security-policy"]
    beyond = client.get(url, headers={"range": f"bytes={len(film)}-"})
    assert beyond.status_code == 416


def test_the_media_of_a_session_without_a_journal_go_when_it_closes(
    client: TestClient, engine: FakeEngine
) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()["id"]
    engine.session.queue.put_nowait(shot())
    (kept,) = frame(client, session)["media"]
    _, path = client.app.state.context.registry.get(session).media(kept["id"])  # type: ignore[attr-defined]
    assert path.read_bytes() == PNG

    client.delete(f"/sessions/{session}")
    assert not path.parent.exists()
