import io
import sys
import wave
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api.app import create_app
from wolf_api.auth import hash_password
from wolf_api.settings import Settings
from wolf_voice.fake import SPEAKS
from wolf_voice.model import SPEAKING
from wolf_voice.speaker import Speaker

type Serve = Callable[..., TestClient]
LINE = {"text": "Clean the car.", "language": "en"}


@pytest.fixture
def serve(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Serve]:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    running: list[TestClient] = []

    def start(speaker: Speaker | None = None, **settings: object) -> TestClient:
        engine = GuardedEngine(FakeEngine(None), UsageGuard(limits={}))
        chosen = Settings(projects_root=tmp_path, limits={}, **settings)  # type: ignore[arg-type]
        client = TestClient(create_app(engine, chosen, speaker=speaker))
        running.append(client.__enter__())
        return client

    yield start
    for client in running:
        client.__exit__(None, None, None)


def test_a_piece_of_a_message_comes_back_as_a_sound(serve: Serve) -> None:
    client = serve(Speaker(SPEAKS))
    assert client.get("/options").json()["speech"] is True
    said = client.post("/speech", json=LINE)
    assert said.headers["content-type"] == "audio/wav"
    with wave.open(io.BytesIO(said.content)) as sound:
        assert sound.getnframes() > 0


def test_what_has_nothing_to_say_is_an_answer_with_no_sound(serve: Serve) -> None:
    mute = "from wolf_voice.frames import serve; import sys; "
    mute += "serve(lambda *_: b'', sys.stdin.buffer, sys.stdout.buffer)"
    said = serve(Speaker((sys.executable, "-c", mute))).post("/speech", json=LINE)
    assert (said.status_code, said.content) == (204, b"")


def test_a_voice_that_fails_says_so(serve: Serve) -> None:
    said = serve(Speaker((sys.executable, "-c", ""))).post("/speech", json=LINE)
    assert (said.status_code, said.json()["code"]) == (502, "speech_failed")


def test_a_piece_too_long_to_be_heard_soon_is_refused(serve: Serve) -> None:
    long = LINE | {"text": "car " * 200}
    assert serve(Speaker(SPEAKS)).post("/speech", json=long).status_code == 422


def test_a_deployment_speaks_only_when_it_is_told_to_and_has_the_model(serve: Serve) -> None:
    mute = serve(voice=True)
    assert mute.get("/options").json()["speech"] is False
    assert mute.post("/speech", json=LINE).json()["code"] == "no_speech"
    SPEAKING.folder().mkdir(parents=True)
    for name in SPEAKING.files:
        (SPEAKING.folder() / name).touch()
    assert serve(voice=False).get("/options").json()["speech"] is False
    assert serve(voice=True).get("/options").json()["speech"] is True


def test_nothing_is_said_to_who_has_not_logged_in(serve: Serve) -> None:
    password = "lots of cream, lots of sugar"  # noqa: S105
    locked = serve(Speaker(SPEAKS), password_hash=hash_password(password), secret="please")  # noqa: S106
    assert locked.post("/speech", json=LINE).status_code == 401
