from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketTestSession

from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api.app import create_app
from wolf_api.saying import gist
from wolf_api.settings import Settings
from wolf_contracts.engine import (
    Media,
    Message,
    PermissionRequest,
    Prompt,
    Question,
    QuestionRequest,
    Text,
    ToolCall,
    TurnFinished,
)

PROMPT = {"type": "prompt", "text": "Clean the car."}


def until(listening: WebSocketTestSession, session: str, text: str) -> dict[str, Any]:
    while True:
        for said in listening.receive_json():
            if (said["session"], said["text"]) == (session, text):
                return dict(said)


def test_whoever_listens_gets_the_last_word_of_each_session_and_reads_none(
    client: TestClient, engine: FakeEngine
) -> None:
    quiet, busy = (
        client.post("/sessions", json={"project": project}).json()["id"]
        for project in ("house", "car")
    )
    client.post(f"/sessions/{quiet}/commands", json={**PROMPT, "text": "Paint the **house**."})
    with client.websocket_connect("/said") as listening:
        assert listening.receive_json() == [
            {"session": quiet, "kind": "prompt", "text": "Paint the house."}
        ]
        client.post(f"/sessions/{busy}/commands", json=PROMPT)
        assert until(listening, busy, "Clean the car.")["kind"] == "prompt"
        engine.session.queue.put_nowait(Text(text="It is handled."))
        engine.session.queue.put_nowait(TurnFinished(outcome="completed"))
        assert until(listening, busy, "It is handled.")["kind"] == "answer"
        assert client.get(f"/sessions/{busy}").json()["unread"]


def test_the_last_word_is_known_again_after_a_restart(tmp_path: Path) -> None:
    (tmp_path / "projects" / "car").mkdir(parents=True)
    settings = Settings(projects_root=tmp_path / "projects", data_dir=tmp_path / "data")

    def process(engine: FakeEngine) -> TestClient:
        return TestClient(create_app(GuardedEngine(engine, UsageGuard(limits={})), settings))

    engine = FakeEngine()
    with process(engine) as first, first.websocket_connect("/said") as listening:
        session = first.post("/sessions", json={"project": "car"}).json()["id"]
        first.post(f"/sessions/{session}/commands", json=PROMPT)
        engine.session.queue.put_nowait(Text(text="It is handled."))
        engine.session.queue.put_nowait(TurnFinished(outcome="completed"))
        until(listening, session, "It is handled.")
    with process(FakeEngine()) as second, second.websocket_connect("/said") as listening:
        assert listening.receive_json() == [
            {"session": session, "kind": "answer", "text": "It is handled."}
        ]


@pytest.mark.parametrize(
    ("event", "said"),
    [
        (Prompt(text="", media=[Media(mime="image/png", name="car.png")]), ("prompt", "car.png")),
        (Text(text="From a sub-agent.", parent="call-1"), None),
        (ToolCall(call_id="c1", tool="Bash", input={"command": "ls"}), None),
        (
            PermissionRequest(request_id="r1", tool="Bash", input={"command": "rm seats"}),
            ("question", "Bash: rm seats"),
        ),
        (
            QuestionRequest(
                request_id="r2", questions=[Question(question="Which car?", header="", options=[])]
            ),
            ("question", "Which car?"),
        ),
        (TurnFinished(outcome="completed", detail="All good."), None),
        (TurnFinished(outcome="refused", detail="At the limit."), ("failure", "At the limit.")),
        (TurnFinished(outcome="cancelled"), None),
    ],
)
def test_only_what_is_for_the_person_counts_as_said(
    event: Message, said: tuple[str, str] | None
) -> None:
    assert gist(event) == said
