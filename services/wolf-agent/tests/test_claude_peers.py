from collections.abc import Callable

from wolf_agent.claude_peers import peer_tools
from wolf_contracts import engine as wire


def answering(command: Callable[[str], wire.Command]) -> tuple[list[wire.Event], object]:
    """An asker that records what was asked and answers with the command built for it."""
    asked: list[wire.Event] = []

    async def ask(asking: Callable[[str], wire.Event]) -> wire.Command:
        asked.append(asking("r1"))
        return command("r1")

    return asked, ask


async def test_the_other_sessions_are_listed_one_a_line() -> None:
    peers = [
        wire.Peer(id="a2", project="car", title="Clean the seats", state="busy"),
        wire.Peer(id="a3", project="house"),
        wire.Peer(id="a4", project=None, title="Name a boat"),
    ]
    asked, ask = answering(lambda request_id: wire.PeersAnswer(request_id=request_id, peers=peers))
    listing, _ = peer_tools(ask)  # type: ignore[arg-type]
    listed = await listing.handler({})
    assert asked == [wire.PeersRequest(request_id="r1")]
    assert listed["content"][0]["text"].splitlines() == [
        "a2  busy  project car  Clean the seats",
        "a3  idle  project house  (no prompt yet)",
        "a4  idle  temporary chat  Name a boat",
    ]

    _, alone = answering(lambda request_id: wire.PeersAnswer(request_id=request_id, peers=[]))
    nobody = await peer_tools(alone)[0].handler({})  # type: ignore[arg-type]
    assert nobody["content"][0]["text"] == "There is no other session."


async def test_a_message_is_handed_over_and_what_became_of_it_is_said_at_once() -> None:
    told = "Delivered. Its answer will arrive in this conversation."
    asked, ask = answering(lambda request_id: wire.PeerReply(request_id=request_id, text=told))
    _, messaging = peer_tools(ask)  # type: ignore[arg-type]
    done = await messaging.handler({"session": "a2", "message": "Is the car clean?"})
    assert asked == [wire.PeerMessage(request_id="r1", to="a2", text="Is the car clean?")]
    assert (done["content"][0]["text"], done["is_error"]) == (told, False)

    _, refused = answering(
        lambda request_id: wire.PeerReply(request_id=request_id, text="No session a9.", failed=True)
    )
    unknown = await peer_tools(refused)[1].handler({"session": "a9", "message": "Hello?"})  # type: ignore[arg-type]
    assert (unknown["content"][0]["text"], unknown["is_error"]) == ("No session a9.", True)
