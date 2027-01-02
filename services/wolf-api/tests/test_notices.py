import asyncio
import json
import logging
import shutil
import sys
from collections import namedtuple
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient
from websockets.asyncio import client as socket

from wolf_agent.engine import SessionSpec
from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api import serve
from wolf_api.app import create_app
from wolf_api.people.accounts import People
from wolf_api.people.database import connect
from wolf_api.people.sharing import Sharing
from wolf_api.push import herald as rules
from wolf_api.push.devices import Devices
from wolf_api.push.fake import Phone
from wolf_api.push.herald import Herald
from wolf_api.push.seal import decode
from wolf_api.saying import shortened
from wolf_api.sessions import Letter, LiveSession
from wolf_api.settings import Settings
from wolf_contracts import engine as wire
from wolf_contracts.api import Notice, PersonChange

DONE = wire.TurnFinished(outcome="completed")
ASKED = wire.QuestionRequest(request_id="q1", questions=[wire.Question(question="Oak or pine?")])


@pytest.fixture
def phone() -> Phone:
    return Phone()


@pytest.fixture
def herald(phone: Phone) -> Herald:
    herald = Herald(Devices(), phone.post)
    herald.devices.put("a-phone", phone.device())
    return herald


@pytest.fixture
async def session(herald: Herald, engine: FakeEngine) -> AsyncIterator[LiveSession]:
    session = LiveSession("car", SessionSpec(cwd=Path("/srv/car")), engine.open)
    session.hearing = herald.hear
    await session.connect()
    yield session
    await session.close()


async def turn(session: LiveSession, engine: FakeEngine, *events: wire.Event) -> None:
    """A turn that says `events`, all of them taken in."""
    if not session.working:
        await session.send(wire.Prompt(text="Clean the car."))
    frames = session.frames(after=session.said)
    for event in events:
        engine.session.queue.put_nowait(event)
        await anext(frames)


async def test_a_turn_that_ends_with_nobody_looking_is_told_with_what_it_said_last(
    session: LiveSession, engine: FakeEngine, phone: Phone
) -> None:
    said = wire.Text(text="**Done.** The `trunk` is clean.")
    inner = wire.Text(text="From a sub-agent.", parent="c1")
    await turn(session, engine, wire.Text(text="On it."), said, inner, DONE)
    assert await phone.next() == Notice(
        kind="finished",
        text="Done. The trunk is clean.",
        session=session.id,
        project="car",
        title="Clean the car.",
    )
    (headers,) = phone.sent
    assert headers["Topic"] == session.id and headers["Urgency"] == "normal"


async def test_what_waits_for_the_person_is_told_at_once(
    session: LiveSession, engine: FakeEngine, phone: Phone
) -> None:
    await turn(session, engine, ASKED)
    asked = await phone.next()
    assert (asked.kind, asked.text) == ("question", "Oak or pine?")
    leave = wire.PermissionRequest(request_id="p1", tool="Bash", input={"command": "rm -r trunk"})
    await turn(session, engine, leave)
    wanted = await phone.next()
    assert (wanted.kind, wanted.text) == ("permission", "Bash: rm -r trunk")
    assert phone.sent[-1]["Urgency"] == "high"


@pytest.mark.parametrize(
    ("end", "text"),
    [
        (wire.TurnFinished(outcome="failed", detail="The login expired."), "The login expired."),
        (wire.TurnFinished(outcome="cancelled", detail="The limit is near."), "The limit is near."),
        (wire.TurnFinished(outcome="cancelled"), None),
    ],
)
async def test_a_turn_cut_short_is_told_unless_the_person_cut_it(
    session: LiveSession, engine: FakeEngine, phone: Phone, end: wire.Event, text: str | None
) -> None:
    await turn(session, engine, end)
    if text is None:
        assert await phone.quiet()
    else:
        told = await phone.next()
        assert (told.kind, told.text) == ("failed", text)


async def test_an_end_that_goes_on_or_that_answers_another_session_is_nobodys_news(
    session: LiveSession, engine: FakeEngine, phone: Phone
) -> None:
    await session.send(wire.Prompt(text="Clean the car."))
    await session.send(wire.Prompt(text="And the seats."))
    queued = engine.session.received[-1]
    assert isinstance(queued, wire.Prompt) and queued.id
    await turn(session, engine, DONE)
    assert await phone.quiet()
    await turn(session, engine, wire.PromptTaken(prompt_id=queued.id), DONE)
    assert (await phone.next()).kind == "finished"

    other = LiveSession("house", SessionSpec(cwd=Path("/srv/house")), engine.open)
    await session.deliver(Letter(text="How is it going?", sender=other))
    await turn(session, engine, wire.Text(text="Well."), DONE)
    assert await phone.quiet()


async def test_whoever_is_looking_is_not_told_of_what_they_see(
    session: LiveSession, engine: FakeEngine, herald: Herald, phone: Phone
) -> None:
    herald.look(session, True)
    herald.look(session, True)
    await turn(session, engine, DONE)
    herald.look(session, False)
    # One page more shows it, and its person was there a moment ago.
    herald.look(session, False)
    assert await phone.quiet()


async def test_whoever_had_gone_when_it_ended_is_told_once_that_is_known(
    session: LiveSession, engine: FakeEngine, herald: Herald, phone: Phone
) -> None:
    herald.look(session, True)
    await turn(session, engine, DONE)
    herald.look(session, False, idle=60)
    assert (await phone.next()).kind == "finished"


async def test_a_question_seen_and_left_unanswered_is_told_on_leaving(
    session: LiveSession, engine: FakeEngine, herald: Herald, phone: Phone
) -> None:
    herald.look(session, True)
    await turn(session, engine, ASKED)
    assert await phone.quiet()
    herald.look(session, False)
    assert (await phone.next()).kind == "question"

    herald.look(session, True)
    await turn(session, engine, ASKED)
    await session.send(wire.QuestionAnswer(request_id="q1", answers={"Oak or pine?": "Oak"}))
    herald.look(session, False, idle=60)
    assert await phone.quiet()


async def test_a_device_is_told_only_of_what_it_asked_for(
    session: LiveSession, engine: FakeEngine, herald: Herald, phone: Phone
) -> None:
    herald.devices.put("a-phone", phone.device("jobs", "waiting"))
    await turn(session, engine, DONE)
    assert await phone.quiet()
    await session.send(wire.Prompt(text="Check the oil.", sender="Oil", job=True))
    await turn(session, engine, DONE)
    assert (await phone.next()).title == "Clean the car."

    herald.devices.put("a-phone", phone.device(mine=True))
    await turn(session, engine, DONE)
    assert await phone.quiet()
    herald.devices.wrote("a-phone", session.id)
    await turn(session, engine, DONE)
    assert (await phone.next()).kind == "finished"


async def test_a_disk_nearly_full_is_told_once_each_time_it_gets_there(
    herald: Herald, phone: Phone, monkeypatch: pytest.MonkeyPatch
) -> None:
    used = iter([0.5, 0.91, 0.93, 0.88, 0.92, 0.6, 0.95])
    disk = namedtuple("disk", "used total")
    monkeypatch.setattr(shutil, "disk_usage", lambda _: disk(next(used), 1))
    monkeypatch.setattr(rules, "DISK_EVERY", 0)
    with pytest.raises(ValueError):
        await herald.watch(Path("/srv"))
    assert [(await phone.next()).text for _ in range(2)] == ["91%", "95%"]
    assert await phone.quiet()


def test_what_was_said_is_cut_to_what_a_phone_shows() -> None:
    long = shortened("# Clean\n\n" + "word " * 200)
    assert long.startswith("Clean word") and long.endswith("word…") and len(long) <= 241


def test_a_device_is_greeted_once_and_knows_the_sessions_it_writes_to(
    engine: FakeEngine, tmp_path: Path
) -> None:
    (tmp_path / "car").mkdir()
    phone = Phone()
    settings = Settings(projects_root=tmp_path, limits={})
    guarded = GuardedEngine(engine, UsageGuard(limits={}))
    app = create_app(guarded, settings, herald=Herald(Devices(), phone.post))
    with TestClient(app) as client:
        assert len(decode(client.get("/push/key").json()["key"])) == 65
        device = phone.device(mine=True).model_dump()
        for _ in range(2):
            assert client.put("/push/devices/a-phone1", json=device).status_code == 204
        assert client.portal is not None
        assert client.portal.call(phone.next).kind == "hello"

        session = client.post("/sessions", json={"project": "car"}).json()["id"]
        prompt = {"type": "prompt", "text": "Clean the car."}
        for headers in ({}, {"x-wolf-device": "a-phone1"}):
            client.post(f"/sessions/{session}/commands", json=prompt, headers=headers)
            engine.session.queue.put_nowait(DONE)
            while client.get(f"/sessions/{session}").json()["state"] == "busy":
                pass
        assert client.portal.call(phone.next).session == session
        assert client.portal.call(phone.quiet)

        # The page of the session says somebody looks at it, then leaves.
        with client.websocket_connect(f"/sessions/{session}/stream?batch=true") as stream:
            stream.receive_json()
            stream.send_json({"type": "look", "on": True})
            client.post(f"/sessions/{session}/commands", json=prompt)
            engine.session.queue.put_nowait(ASKED)
            while not client.get(f"/sessions/{session}").json()["waiting"]:
                pass
            assert client.portal.call(phone.quiet)
        assert client.portal.call(phone.next).kind == "question"

        assert client.delete("/push/devices/a-phone1").status_code == 204
        engine.session.queue.put_nowait(DONE)
        while client.get(f"/sessions/{session}").json()["state"] == "busy":
            pass
        assert client.portal.call(phone.quiet)
        plain = {**device, "endpoint": "http://push.test"}
        assert client.put("/push/devices/a-phone1", json=plain).status_code == 422


@pytest.mark.parametrize(("code", "told"), [(1005, True), (1000, False), (1001, False)])
def test_an_end_sent_to_a_page_cut_off_is_told_and_one_seen_before_leaving_is_not(
    code: int, told: bool, engine: FakeEngine, phone: Phone, tmp_path: Path
) -> None:
    (tmp_path / "car").mkdir()
    herald = Herald(Devices(), phone.post)
    herald.devices.put("a-phone", phone.device())
    app = create_app(
        GuardedEngine(engine, UsageGuard(limits={})),
        Settings(projects_root=tmp_path),
        herald=herald,
    )
    with TestClient(app) as client:
        assert client.portal is not None
        session = client.post("/sessions", json={"project": "car"}).json()["id"]
        with client.websocket_connect(f"/sessions/{session}/stream?batch=true") as stream:
            stream.receive_json()
            stream.send_json({"type": "look", "on": True})
            prompt = {"type": "prompt", "text": "Clean the car."}
            client.post(f"/sessions/{session}/commands", json=prompt)
            engine.session.queue.put_nowait(DONE)
            while client.get(f"/sessions/{session}").json()["state"] == "busy":
                pass
            assert client.portal.call(phone.quiet)
            stream.close(code)
        assert client.portal.call(phone.quiet) is not told


async def test_an_end_is_soon_told_to_whoever_stopped_answering_before_it(
    engine: FakeEngine,
    phone: Phone,
    herald: Herald,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    given: dict[str, Any] = {}
    monkeypatch.setattr(uvicorn, "run", lambda _, **options: given.update(options))
    monkeypatch.setattr(sys, "argv", ["wolf-api", "--port", "0"])
    serve.main()
    given |= {"factory": False, "log_config": None, "ws_ping_interval": 0.1, "ws_ping_timeout": 0.5}

    (tmp_path / "car").mkdir()
    guarded = GuardedEngine(engine, UsageGuard(limits={}))
    app = create_app(guarded, Settings(projects_root=tmp_path), herald=herald)
    server = uvicorn.Server(uvicorn.Config(app, **given))
    serving = asyncio.create_task(server.serve())
    while not server.started:  # noqa: ASYNC110, uvicorn has no event to wait on
        await asyncio.sleep(0.01)
    place = f"127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"

    async with httpx.AsyncClient(base_url=f"http://{place}") as client:
        session = (await client.post("/sessions", json={"project": "car"})).json()["id"]
        stream = f"ws://{place}/sessions/{session}/stream?batch=true"
        async with socket.connect(stream, compression=None) as page:
            await page.recv()
            await page.send(json.dumps({"type": "look", "on": True}))
            # Out of reach, and with more on its way than the connection holds.
            page.transport.pause_reading()
            prompt = {"type": "prompt", "text": "x" * 10_000_000}
            await client.post(f"/sessions/{session}/commands", json=prompt)
            engine.session.queue.put_nowait(DONE)
            assert (await phone.next()).kind == "finished"
            page.transport.abort()
    server.should_exit = True
    await serving
    assert [entry for entry in caplog.records if entry.levelno >= logging.ERROR] == []


async def test_a_notice_reaches_whoever_opened_the_session_and_still_sees_it(
    engine: FakeEngine, phone: Phone
) -> None:
    database = connect()
    people = People(database)
    people.change("admin", PersonChange(email="wolf@example.com"))
    mia = people.invite("mia@example.com").person.id
    herald = Herald(Devices(), phone.post)
    herald.sharing = sharing = Sharing(database)
    herald.devices.put("her-phone", phone.device(), mia)
    session = LiveSession("car", SessionSpec(cwd=Path("/srv/car")), engine.open)
    session.hearing = herald.hear
    await session.connect()

    sharing.share("car", mia)
    await turn(session, engine, DONE)
    assert await phone.quiet()
    session.read(session.said, mia)
    await turn(session, engine, DONE)
    assert (await phone.next()).kind == "finished"
    sharing.unshare("car", mia)
    await turn(session, engine, DONE)
    assert await phone.quiet()
    await session.close()
