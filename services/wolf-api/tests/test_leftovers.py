import asyncio
import os
import subprocess
import sys
import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from wolf_agent.engine import MARK
from wolf_api import leftovers

pytestmark = pytest.mark.skipif(not leftovers.PROCESSES.is_dir(), reason="no /proc to look in")
SLEEP = "import time; print('up', flush=True); time.sleep(60)"
# Started on its own and deaf to a polite request: what a daemon a session left looks like.
STUBBORN = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); " + SLEEP


@pytest.fixture
def started() -> Iterator[list[subprocess.Popen[str]]]:
    running: list[subprocess.Popen[str]] = []
    yield running
    for process in running:
        process.kill()
        process.wait()


def start(started: list[subprocess.Popen[str]], mark: str, code: str = SLEEP) -> int:
    env = {name: value for name, value in os.environ.items() if name != MARK}
    if mark:
        env[MARK] = mark
    process = subprocess.Popen(  # noqa: S603
        [sys.executable, "-c", code],
        env=env,
        stdout=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    assert process.stdout is not None and process.stdout.readline() == "up\n"
    started.append(process)
    return process.pid


def gone(process: subprocess.Popen[str], seconds: float = 3) -> bool:
    try:
        process.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        return False
    return True


async def test_what_a_session_left_running_ends_and_nothing_of_anyone_else(
    started: list[subprocess.Popen[str]],
) -> None:
    mine = start(started, "s1")
    other = start(started, "s2")
    start(started, "")
    assert leftovers.marked("s1") == [mine]

    assert await leftovers.end("s1") == 1
    assert gone(started[0])
    assert not any(gone(process, 0.2) for process in started[1:])
    assert leftovers.marked("s2") == [other]


async def test_a_process_that_will_not_end_when_asked_is_ended_after_its_grace(
    started: list[subprocess.Popen[str]],
) -> None:
    start(started, "s1", STUBBORN)
    begun = time.monotonic()
    assert await leftovers.end("s1", grace=0.3) == 1
    assert gone(started[0])
    assert time.monotonic() - begun < 2


@pytest.mark.parametrize("put_away", ["archive", "close"])
def test_a_session_archived_or_closed_leaves_nothing_running(
    client: TestClient, started: list[subprocess.Popen[str]], put_away: str
) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()["id"]
    start(started, session)
    if put_away == "archive":
        client.patch(f"/sessions/{session}", json={"archived": True})
    else:
        client.delete(f"/sessions/{session}")
    assert gone(started[0], 10)


async def test_a_session_with_no_mark_ends_nothing() -> None:
    assert await asyncio.wait_for(leftovers.end(""), 1) == 0


def test_a_person_ends_what_an_idle_session_left_running_and_the_session_stays(
    client: TestClient, started: list[subprocess.Popen[str]]
) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()["id"]
    start(started, session)
    assert client.delete(f"/machine/sessions/{session}/processes").status_code == 204
    assert gone(started[0], 10)
    assert client.get(f"/sessions/{session}").json()["state"] == "idle"


def test_what_a_closed_session_left_behind_ends_too(
    client: TestClient, started: list[subprocess.Popen[str]]
) -> None:
    start(started, "closed-long-ago")
    assert client.delete("/machine/sessions/closed-long-ago/processes").status_code == 204
    assert gone(started[0], 10)


def test_what_a_session_at_work_runs_is_left_alone(
    client: TestClient, started: list[subprocess.Popen[str]]
) -> None:
    session = client.post("/sessions", json={"project": "car"}).json()["id"]
    start(started, session)
    client.post(f"/sessions/{session}/commands", json={"type": "prompt", "text": "Clean it."})
    refused = client.delete(f"/machine/sessions/{session}/processes")
    assert (refused.status_code, refused.json()["code"]) == (409, "session_busy")
    assert not gone(started[0], 0.3)
