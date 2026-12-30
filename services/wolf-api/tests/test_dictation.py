import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api.app import create_app
from wolf_api.auth import hash_password
from wolf_api.dictation import NO_VOICE, VOICE_FAILED
from wolf_api.settings import Settings
from wolf_voice.fake import COMMAND, LINE
from wolf_voice.frames import RATE
from wolf_voice.model import HEARING
from wolf_voice.transcriber import Transcriber

SECOND = b"\x00\x40" * RATE
type Serve = Callable[..., TestClient]


@pytest.fixture
def serve(tmp_path: Path) -> Iterator[Serve]:
    """A service of its own for each test, over projects named `car` and `the-bonnie`."""
    running: list[TestClient] = []
    for name in ("car", "the-bonnie"):
        (tmp_path / name).mkdir()

    def start(voice: Transcriber | None = None, **settings: object) -> TestClient:
        engine = GuardedEngine(FakeEngine(None), UsageGuard(limits={}))
        on = voice is not None
        chosen = Settings(projects_root=tmp_path, limits={}, hears=on, **settings)  # type: ignore[arg-type]
        client = TestClient(create_app(engine, chosen, voice=voice))
        running.append(client.__enter__())
        return client

    yield start
    for client in running:
        client.__exit__(None, None, None)


def test_the_text_comes_while_the_person_speaks_and_whole_once_they_are_done(serve: Serve) -> None:
    with serve(Transcriber(COMMAND)).websocket_connect("/dictation") as socket:
        socket.send_bytes(SECOND)
        assert socket.receive_json() == {"text": "Clean the", "done": False}
        socket.send_bytes(SECOND)
        assert socket.receive_json() == {"text": "Clean the car, line", "done": False}
        socket.send_bytes(SECOND * 6)
        socket.send_text("")
        while not (last := socket.receive_json())["done"]:
            pass
        assert last["text"] == LINE
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_json()
    assert closed.value.code == 1000


def test_a_model_slow_to_start_does_not_slow_the_text_that_follows(serve: Serve) -> None:
    slow = "import runpy, time; time.sleep(1); "
    slow += "runpy.run_module('wolf_voice.fake', run_name='__main__')"
    voice = Transcriber((sys.executable, "-c", slow))
    with serve(voice).websocket_connect("/dictation") as socket:
        socket.send_bytes(SECOND)
        socket.receive_json()
        started = time.monotonic()
        socket.send_bytes(SECOND)
        socket.receive_json()
    assert time.monotonic() - started < 1


def test_the_names_of_the_projects_are_among_the_words_expected(serve: Serve) -> None:
    echo = "from wolf_voice.frames import serve; import sys; "
    echo += (
        "serve(lambda words, _: words.replace(b'\\n', b'/'), sys.stdin.buffer, sys.stdout.buffer)"
    )
    voice = Transcriber((sys.executable, "-c", echo))
    with serve(voice).websocket_connect("/dictation") as socket:
        socket.send_bytes(SECOND)
        words = socket.receive_json()["text"].split("/")
    assert {"pull request", "car", "the bonnie"} <= set(words)


def test_a_voice_that_fails_ends_the_dictation_and_says_so(serve: Serve) -> None:
    broken = Transcriber((sys.executable, "-c", ""))
    with serve(broken).websocket_connect("/dictation") as socket:
        socket.send_bytes(SECOND)
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_json()
    assert closed.value.code == VOICE_FAILED


def test_a_login_that_ends_while_the_voice_starts_ends_the_dictation_and_makes_no_error(
    serve: Serve,
) -> None:
    password = "lots of cream, lots of sugar"  # noqa: S105
    slow = Transcriber((sys.executable, "-c", "import time; time.sleep(0.5)"))
    client = serve(slow, password_hash=hash_password(password), secret="please")  # noqa: S106
    client.post("/login", json={"password": password})
    with client.websocket_connect("/dictation") as socket:
        client.post("/logout")
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_json()
        time.sleep(0.7)
    assert closed.value.code == 4401


def test_a_deployment_hears_only_when_it_is_told_to_and_has_the_model(
    serve: Serve, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    deaf = serve(voice=None)
    assert deaf.get("/options").json()["voice"] is False
    with (
        deaf.websocket_connect("/dictation") as socket,
        pytest.raises(WebSocketDisconnect) as closed,
    ):
        socket.receive_json()
    assert closed.value.code == NO_VOICE

    from_env = Settings.from_env({"WOLF_PROJECTS_ROOT": str(tmp_path), "WOLF_VOICE": "on"})
    engine = GuardedEngine(FakeEngine(None), UsageGuard(limits={}))
    assert create_app(engine, from_env).state.context.voice is None
    HEARING.folder().mkdir(parents=True)
    for name in HEARING.files:
        (HEARING.folder() / name).touch()
    assert create_app(engine, from_env).state.context.voice is not None


def test_nobody_is_heard_before_they_log_in(serve: Serve) -> None:
    password = "lots of cream, lots of sugar"  # noqa: S105
    locked = serve(Transcriber(COMMAND), password_hash=hash_password(password), secret="please")  # noqa: S106
    with pytest.raises(WebSocketDisconnect) as closed, locked.websocket_connect("/dictation"):
        pass
    assert closed.value.code == 4401
