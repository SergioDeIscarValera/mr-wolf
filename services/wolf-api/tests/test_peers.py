import time
from typing import Any

from fastapi.testclient import TestClient

from wolf_agent.fake import FakeEngine, FakeSession
from wolf_contracts.engine import (
    PeerMessage,
    PeerReply,
    PeersAnswer,
    PeersRequest,
    Prompt,
    Text,
    TurnFinished,
)


def two(
    client: TestClient, engine: FakeEngine
) -> tuple[dict[str, Any], FakeSession, dict[str, Any], FakeSession]:
    asker = client.post("/sessions", json={"project": "house"}).json()
    asking = engine.session
    other = client.post("/sessions", json={"project": "car"}).json()
    return asker, asking, other, engine.session


def received(client: TestClient, session: FakeSession, kind: type, seconds: float = 3) -> Any:
    """Waits for the session to be sent a command of that kind: the relay runs on its own."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        for command in session.received:
            if isinstance(command, kind):
                return command
        # The server of the test runs in a thread of its own: a request is what wakes it.
        client.get("/health")
    raise AssertionError(f"no {kind.__name__} in {session.received}")


def test_a_session_is_told_which_others_there_are(client: TestClient, engine: FakeEngine) -> None:
    _, asking, other, _ = two(client, engine)
    client.post(f"/sessions/{other['id']}/commands", json={"type": "prompt", "text": "Clean it."})
    asking.queue.put_nowait(PeersRequest(request_id="p1"))
    (peer,) = received(client, asking, PeersAnswer).peers
    assert (peer.id, peer.project, peer.title, peer.state) == (
        other["id"],
        "car",
        "Clean it.",
        "busy",
    )


def test_a_question_reaches_the_other_session_as_a_prompt_and_its_answer_comes_back(
    client: TestClient, engine: FakeEngine
) -> None:
    asker, asking, other, answering = two(client, engine)
    client.post(
        f"/sessions/{asker['id']}/commands", json={"type": "prompt", "text": "Fix the tap."}
    )
    asking.queue.put_nowait(PeerMessage(request_id="p1", to=other["id"][:8], text="Is it clean?"))

    # The other session reads it as a prompt that says who sends it.
    assert received(client, answering, Prompt) == Prompt(text="Is it clean?", sender="Fix the tap.")
    for event in (
        Text(text="Seats done."),
        Text(text="Spotless."),
        TurnFinished(outcome="completed"),
    ):
        answering.queue.put_nowait(event)
    assert received(client, asking, PeerReply) == PeerReply(
        request_id="p1", text="Seats done.\n\nSpotless."
    )

    # The question is a tool call in the chat of who asks, and a prompt in the other: no frame
    # of its own in either.
    with client.websocket_connect(f"/sessions/{other['id']}/stream") as stream:
        assert stream.receive_json()["event"]["sender"] == "Fix the tap."


def test_a_question_that_cannot_be_delivered_says_why(
    client: TestClient, engine: FakeEngine
) -> None:
    _, asking, other, answering = two(client, engine)
    asking.queue.put_nowait(PeerMessage(request_id="p1", to="nobody", text="Hello?"))
    unknown = received(client, asking, PeerReply)
    assert unknown.failed and other["id"] in unknown.text

    client.post(f"/sessions/{other['id']}/commands", json={"type": "prompt", "text": "Clean it."})
    asking.received.clear()
    asking.queue.put_nowait(PeerMessage(request_id="p2", to=other["id"], text="Hello?"))
    busy = received(client, asking, PeerReply)
    assert busy.failed and "already running" in busy.text

    # A turn that ends badly is an answer too: the reason, marked as a failure.
    answering.queue.put_nowait(TurnFinished(outcome="completed"))
    while client.get(f"/sessions/{other['id']}").json()["state"] != "idle":
        pass
    asking.received.clear()
    answering.received.clear()
    asking.queue.put_nowait(PeerMessage(request_id="p3", to=other["id"], text="And now?"))
    received(client, answering, Prompt)
    answering.queue.put_nowait(TurnFinished(outcome="refused", detail="Over the limit."))
    refused = received(client, asking, PeerReply)
    assert refused.failed and "Over the limit." in refused.text
