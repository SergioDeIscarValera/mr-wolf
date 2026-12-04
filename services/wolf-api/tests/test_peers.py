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


def test_the_name_a_person_gave_a_session_is_how_the_others_know_it(
    client: TestClient, engine: FakeEngine
) -> None:
    asker, asking, other, answering = two(client, engine)
    client.post(
        f"/sessions/{asker['id']}/commands", json={"type": "prompt", "text": "Fix the tap."}
    )
    client.patch(f"/sessions/{asker['id']}", json={"title": "Plumbing"})
    client.patch(f"/sessions/{other['id']}", json={"title": "Chevy Nova"})

    asking.queue.put_nowait(PeersRequest(request_id="p1"))
    (peer,) = received(client, asking, PeersAnswer).peers
    assert peer.title == "Chevy Nova"

    asking.queue.put_nowait(PeerMessage(request_id="p2", to=other["id"], text="Is it clean?"))
    received(client, asking, PeerReply)
    (read,) = prompts(answering)
    assert read.sender == "Plumbing"
    assert read.text.startswith("[Message from the session “Plumbing”")


def prompts(session: FakeSession) -> list[Prompt]:
    return [command for command in session.received if isinstance(command, Prompt)]


def settled(client: TestClient, session: dict[str, Any], state: str) -> None:
    while client.get(f"/sessions/{session['id']}").json()["state"] != state:
        pass


def test_a_message_is_delivered_at_once_and_its_answer_comes_back_as_a_message(
    client: TestClient, engine: FakeEngine
) -> None:
    asker, asking, other, answering = two(client, engine)
    client.post(
        f"/sessions/{asker['id']}/commands", json={"type": "prompt", "text": "Fix the tap."}
    )
    asking.queue.put_nowait(PeerMessage(request_id="p1", to=other["id"][:8], text="Is it clean?"))

    # Whoever asks is told at once that it arrived, and goes on with its turn.
    sent = received(client, asking, PeerReply)
    assert (sent.failed, sent.text.split(".")[0]) == (False, "Delivered")
    asking.queue.put_nowait(TurnFinished(outcome="completed"))

    # The other reads it as a prompt: its chat shows the message, its agent also who sent it.
    (read,) = prompts(answering)
    assert read.sender == "Fix the tap."
    assert read.text.startswith("[Message from the session “Fix the tap.”")
    assert read.text.endswith("\n\nIs it clean?")
    with client.websocket_connect(f"/sessions/{other['id']}/stream") as stream:
        shown = stream.receive_json()["event"]
        assert (shown["text"], shown["sender"]) == ("Is it clean?", "Fix the tap.")

    for event in (
        Text(text="Seats done."),
        Text(text="Spotless."),
        TurnFinished(outcome="completed"),
    ):
        answering.queue.put_nowait(event)
    # What it said comes back as a prompt of its own, which starts a turn in who asked.
    settled(client, asker, "busy")
    answer = prompts(asking)[-1]
    assert answer.sender == "Is it clean?"
    assert answer.text.startswith("[The session “Is it clean?” answers your message “Is it clean?”")
    assert answer.text.endswith("\n\nSeats done.\n\nSpotless.")

    # An answer is owed no answer: the turn it starts ends, and nothing goes back.
    asking.queue.put_nowait(Text(text="Good."))
    asking.queue.put_nowait(TurnFinished(outcome="completed"))
    settled(client, asker, "idle")
    assert len(prompts(answering)) == 1


def test_a_message_for_a_busy_session_waits_for_its_turn_to_end(
    client: TestClient, engine: FakeEngine
) -> None:
    _, asking, other, answering = two(client, engine)
    client.post(f"/sessions/{other['id']}/commands", json={"type": "prompt", "text": "Clean it."})
    for number in (1, 2):
        asking.queue.put_nowait(
            PeerMessage(request_id=f"p{number}", to=other["id"], text=f"Q{number}?")
        )
    while len([c for c in asking.received if isinstance(c, PeerReply)]) < 2:
        client.get("/health")
    assert all("waits" in c.text for c in asking.received if isinstance(c, PeerReply))
    assert len(prompts(answering)) == 1

    # Its own turn ends: the first that waited is read, then the second, in the order they came.
    answering.queue.put_nowait(TurnFinished(outcome="completed"))
    while len(prompts(answering)) < 2:
        client.get("/health")
    assert prompts(answering)[1].text.endswith("Q1?")
    answering.queue.put_nowait(TurnFinished(outcome="refused", detail="Over the limit."))
    while len(prompts(answering)) < 3:
        client.get("/health")
    assert prompts(answering)[2].text.endswith("Q2?")
    # A turn that ends badly answers with why.
    refused = prompts(asking)[0]
    assert refused.text.endswith("Its turn was refused. Over the limit.")


def test_a_message_that_cannot_be_delivered_says_why(
    client: TestClient, engine: FakeEngine
) -> None:
    _, asking, other, answering = two(client, engine)
    asking.queue.put_nowait(PeerMessage(request_id="p1", to="nobody", text="Hello?"))
    unknown = received(client, asking, PeerReply)
    assert unknown.failed and other["id"] in unknown.text

    # One closed while a message waited tells whoever sent it.
    client.post(f"/sessions/{other['id']}/commands", json={"type": "prompt", "text": "Clean it."})
    asking.received.clear()
    asking.queue.put_nowait(PeerMessage(request_id="p2", to=other["id"], text="Still there?"))
    received(client, asking, PeerReply)
    client.delete(f"/sessions/{other['id']}")
    while not prompts(asking):
        client.get("/health")
    assert prompts(asking)[0].text.endswith(
        "That session was closed before it answered your message."
    )
    assert answering.received[-1] != prompts(asking)[0]
