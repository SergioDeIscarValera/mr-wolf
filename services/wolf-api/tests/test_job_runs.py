import time
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import ANY

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from wolf_agent.engine import EngineError, SessionSpec
from wolf_agent.fake import FakeEngine, FakeSession
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api import runs
from wolf_api.app import create_app
from wolf_api.jobs import Jobs
from wolf_api.settings import Settings
from wolf_contracts.engine import (
    JobOrder,
    JobReply,
    JobsAnswer,
    JobsRequest,
    Prompt,
    UsageReported,
    Window,
)

USAGE = UsageReported(windows={"five_hour": Window(used=0.3)})
# A Tuesday.
START = datetime(2026, 12, 1, 8, 0)


class Clock:
    now = START

    def __call__(self) -> datetime:
        return self.now


class Wolf:
    """The service on a scripted engine and a clock the test moves."""

    def __init__(self, root: Path, engine: FakeEngine, data: Path | None = None) -> None:
        self.engine, self.clock = engine, Clock()
        settings = Settings(projects_root=root, model="haiku", data_dir=data)
        guarded = GuardedEngine(engine, UsageGuard(limits={"five_hour": 0.8}))
        self.jobs = Jobs(data / "jobs.json" if data else None, self.clock)
        self.app: FastAPI = create_app(guarded, settings, jobs=self.jobs)

    def due(self, client: TestClient, after: timedelta) -> None:
        """Moves the clock on and looks at the jobs, as the service does on its own."""
        self.clock.now = START + after
        assert client.portal is not None
        client.portal.call(runs.run_due, self.app.state.context)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    for name in ("car", "house"):
        (tmp_path / "projects" / name).mkdir(parents=True)
    return tmp_path / "projects"


@pytest.fixture
def wolf(root: Path) -> Wolf:
    return Wolf(root, FakeEngine(*[USAGE] * 20))


@pytest.fixture
def client(wolf: Wolf) -> Iterator[TestClient]:
    with TestClient(wolf.app) as running:
        yield running


def told(client: TestClient, session: FakeSession, kind: type, count: int = 1) -> Any:
    """Waits for the session to be sent that many commands of a kind, and returns the last."""
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        matching = [command for command in session.received if isinstance(command, kind)]
        if len(matching) >= count:
            return matching[-1]
        # The server of the test runs in a thread of its own: a request is what wakes it.
        client.get("/health")
    raise AssertionError(f"no {kind.__name__} number {count} in {session.received}")


def test_an_agent_schedules_a_job_in_its_project_and_changes_and_deletes_it(
    client: TestClient, wolf: Wolf
) -> None:
    client.post("/sessions", json={"project": "car", "effort": "low"})
    agent = wolf.engine.session
    create = JobOrder(
        request_id="j1", action="create", name="Morning", prompt="Check.", schedule="0 9 * * *"
    )
    agent.queue.put_nowait(create)
    said = told(client, agent, JobReply).text
    (job,) = client.get("/jobs").json()
    assert said == (
        f"Scheduled “Morning”, job {job['id']}, in the project car. "
        "It runs next on Tuesday 2026-12-01 at 09:00."
    )
    assert (job["project"], job["model"], job["effort"]) == ("car", "haiku", "low")

    agent.queue.put_nowait(JobsRequest(request_id="j2"))
    assert [listed.name for listed in told(client, agent, JobsAnswer).jobs] == ["Morning"]

    agent.queue.put_nowait(JobOrder(request_id="j3", action="change", job=job["id"], paused=True))
    assert told(client, agent, JobReply, 2).text == "Changed “Morning”. It is paused."
    agent.queue.put_nowait(create.model_copy(update={"request_id": "j4", "schedule": "at nine"}))
    refused = told(client, agent, JobReply, 3)
    assert refused.failed and "five cron fields" in refused.text
    agent.queue.put_nowait(JobOrder(request_id="j5", action="delete", job=job["id"]))
    assert told(client, agent, JobReply, 4).text == "Deleted “Morning”."
    assert client.get("/jobs").json() == []


def test_a_job_that_is_due_tells_its_prompt_to_a_new_session_of_its_project(
    client: TestClient, wolf: Wolf
) -> None:
    job = wolf.jobs.create("car", "Morning", "Check the oil.", "0 9 * * *", "haiku", "low")
    wolf.due(client, timedelta(minutes=59))
    assert client.get("/sessions").json() == []

    wolf.due(client, timedelta(hours=1))
    (session,) = client.get("/sessions").json()
    assert (session["project"], session["job"], session["state"]) == ("car", "Morning", "busy")
    assert (session["effort"], session["title"]) == ("low", "Check the oil.")
    with client.websocket_connect(f"/sessions/{session['id']}/stream") as stream:
        assert stream.receive_json()["event"] == {
            "type": "prompt",
            "text": "Check the oil.",
            "media": [],
            "sender": "Morning",
            "job": True,
            "restart": False,
            "id": ANY,
            "queued": False,
            "author": "admin",
        }
    read = told(client, wolf.engine.session, Prompt).text
    assert read.startswith("[Scheduled job “Morning”") and read.endswith("\n\nCheck the oil.")

    (ran,) = client.get("/jobs").json()
    assert (ran["id"], ran["last_session"]) == (job.id, session["id"])
    assert ran["next_at"] == datetime(2026, 12, 2, 9, 0).timestamp()
    wolf.due(client, timedelta(hours=1, minutes=1))
    assert len(client.get("/sessions").json()) == 1


def test_a_job_whose_project_is_gone_opens_nothing_and_is_not_tried_at_every_look(
    client: TestClient, wolf: Wolf, root: Path
) -> None:
    wolf.jobs.create("house", "Evening", "Lock up.", "0 9 * * *")
    (root / "house").rmdir()
    wolf.due(client, timedelta(hours=1))
    (job,) = client.get("/jobs").json()
    assert client.get("/sessions").json() == []
    assert (job["last_session"], job["last_at"]) == (None, wolf.clock.now.timestamp())


class Broken(FakeEngine):
    async def open(self, spec: SessionSpec) -> FakeSession:
        raise EngineError("The agent is not logged in.")


def test_a_run_that_cannot_start_says_why_in_its_session(root: Path) -> None:
    wolf = Wolf(root, Broken(*[USAGE] * 20))
    wolf.jobs.create("car", "Morning", "Check the oil.", "0 9 * * *")
    with TestClient(wolf.app) as client:
        wolf.due(client, timedelta(hours=1))
        (session,) = client.get("/sessions").json()
        assert (session["job"], session["state"]) == ("Morning", "idle")
        with client.websocket_connect(f"/sessions/{session['id']}/stream") as stream:
            assert stream.receive_json()["event"]["text"] == "Check the oil."
            assert stream.receive_json()["event"] == {
                "type": "turn.finished",
                "outcome": "failed",
                "detail": "The agent is not logged in.",
                "dropped": [],
            }


def test_a_person_pauses_resumes_retunes_and_deletes_a_job_from_the_list(
    client: TestClient, wolf: Wolf
) -> None:
    job = wolf.jobs.create("car", "Morning", "Check.", "0 9 * * *")
    paused = client.patch(f"/jobs/{job.id}", json={"paused": True}).json()
    assert paused["paused"] is True
    wolf.due(client, timedelta(hours=2))
    assert client.get("/sessions").json() == []
    resumed = client.patch(f"/jobs/{job.id}", json={"paused": False}).json()
    assert resumed["next_at"] == datetime(2026, 12, 2, 9, 0).timestamp()

    harder = client.patch(f"/jobs/{job.id}", json={"model": "opus", "effort": "high"}).json()
    assert (harder["model"], harder["effort"], harder["paused"]) == ("opus", "high", False)
    wolf.due(client, timedelta(days=1, hours=1))
    (run,) = client.get("/sessions").json()
    assert (run["model"], run["effort"]) == ("opus", "high")

    assert client.delete(f"/jobs/{job.id}").status_code == 204
    missing = client.delete(f"/jobs/{job.id}")
    assert (missing.status_code, missing.json()["code"]) == (404, "job_not_found")


def test_jobs_and_the_sessions_they_opened_are_there_after_a_restart(root: Path) -> None:
    data = root.parent / "data"
    first = Wolf(root, FakeEngine(*[USAGE] * 20), data)
    first.jobs.create("car", "Morning", "Check the oil.", "0 9 * * *")
    with TestClient(first.app) as client:
        first.due(client, timedelta(hours=1))
        (before,) = client.get("/sessions").json()

    with TestClient(Wolf(root, FakeEngine(*[USAGE] * 20), data).app) as client:
        (after,) = client.get("/sessions").json()
        (job,) = client.get("/jobs").json()
    assert (after["id"], after["job"]) == (before["id"], "Morning")
    assert job["last_session"] == before["id"]
