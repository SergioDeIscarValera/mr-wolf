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
    ]
    asked, ask = answering(lambda request_id: wire.PeersAnswer(request_id=request_id, peers=peers))
    listing, _ = peer_tools(ask)  # type: ignore[arg-type]
    listed = await listing.handler({})
    assert asked == [wire.PeersRequest(request_id="r1")]
    assert listed["content"][0]["text"].splitlines() == [
        "a2  busy  project car  Clean the seats",
        "a3  idle  project house  (no prompt yet)",
    ]

    _, alone = answering(lambda request_id: wire.PeersAnswer(request_id=request_id, peers=[]))
    nobody = await peer_tools(alone)[0].handler({})  # type: ignore[arg-type]
    assert nobody["content"][0]["text"] == "There is no other session."


async def test_asking_a_session_brings_its_answer_back_or_why_there_is_none() -> None:
    asked, ask = answering(
        lambda request_id: wire.PeerReply(request_id=request_id, text="Spotless.")
    )
    _, asking = peer_tools(ask)  # type: ignore[arg-type]
    answer = await asking.handler({"session": "a2", "message": "Is the car clean?"})
    assert asked == [wire.PeerMessage(request_id="r1", to="a2", text="Is the car clean?")]
    assert (answer["content"][0]["text"], answer["is_error"]) == ("Spotless.", False)

    _, refused = answering(
        lambda request_id: wire.PeerReply(request_id=request_id, text="It is busy.", failed=True)
    )
    busy = await peer_tools(refused)[1].handler({"session": "a2", "message": "Hello?"})  # type: ignore[arg-type]
    assert (busy["content"][0]["text"], busy["is_error"]) == ("It is busy.", True)
