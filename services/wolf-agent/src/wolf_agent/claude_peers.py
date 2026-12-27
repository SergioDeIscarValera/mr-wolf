"""Tools for a Claude session to talk to the other sessions of the same control room."""

from collections.abc import Awaitable, Callable
from typing import Any

import claude_agent_sdk as sdk

from wolf_contracts import engine as wire

# Asks whoever holds the session something, by the event built for a request id, and waits.
type Asker = Callable[[Callable[[str], wire.Event]], Awaitable[wire.Command]]
LIST, MESSAGE = "list_sessions", "message_session"
# Claude Code has messaging of its own between the sessions of a machine. Nothing here
# listens to it, so a message sent that way is never seen or answered.
NATIVE = ["SendMessage", "ListAgents"]


def _said(text: str, failed: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "is_error": failed}


def _place(peer: wire.Peer) -> str:
    return "temporary chat" if peer.project is None else f"project {peer.project}"


def peer_tools(ask: Asker) -> list[sdk.SdkMcpTool[Any]]:
    @sdk.tool(
        LIST,
        "List the other sessions of this control room: each has an id, the project it works "
        "in, its name, which is the one a person gave it or else the start of its first prompt, "
        "and whether it is idle or busy, or idle with work it left running in the background.",
        {"type": "object", "properties": {}},
    )
    async def list_sessions(_arguments: dict[str, Any]) -> dict[str, Any]:
        answer = await ask(lambda request_id: wire.PeersRequest(request_id=request_id))
        if not isinstance(answer, wire.PeersAnswer) or not answer.peers:
            return _said("There is no other session.")
        lines = (
            f"{peer.id}  {peer.state}  {_place(peer)}  {peer.title or '(no prompt yet)'}"
            for peer in answer.peers
        )
        return _said("\n".join(lines))

    @sdk.tool(
        MESSAGE,
        "Send a message to another session of this control room. It returns at once: you are "
        "told whether the message was delivered or waits behind the turn that session is in. "
        "The session reads it as a prompt, works on it with its own project and memory, and "
        "what it says arrives later in this conversation as a message from it. Do not wait or "
        "ask again in the meantime. Say everything it needs: it does not see this conversation.",
        {
            "type": "object",
            "properties": {
                "session": {"type": "string", "description": "Its id, from list_sessions."},
                "message": {"type": "string", "description": "What you tell it or ask of it."},
            },
            "required": ["session", "message"],
        },
    )
    async def message_session(arguments: dict[str, Any]) -> dict[str, Any]:
        to, text = str(arguments["session"]), str(arguments["message"])
        reply = await ask(
            lambda request_id: wire.PeerMessage(request_id=request_id, to=to, text=text)
        )
        if not isinstance(reply, wire.PeerReply):
            return _said("The message could not be handed over.", failed=True)
        return _said(reply.text, failed=reply.failed)

    return [list_sessions, message_session]
