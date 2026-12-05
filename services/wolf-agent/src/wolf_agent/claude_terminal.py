"""A command handed to the person, for the terminal they have beside the chat."""

from collections.abc import Callable
from typing import Any

import claude_agent_sdk as sdk

from wolf_contracts import engine as wire

SUGGEST = "suggest_command"


def suggester(emit: Callable[[wire.Event], None]) -> sdk.SdkMcpTool[Any]:
    """A tool for the agent to give the person a command that only they can run."""

    @sdk.tool(
        SUGGEST,
        "Give the person you work for a command to run in their own terminal, for a step only "
        "they can take: one that needs sudo, a password, a passphrase, a security key or a "
        "login typed in a terminal. It appears in their chat with a button that opens their "
        "terminal with the command written at the prompt, and they run it themselves. You do "
        "not see what it prints unless they send it to you.",
        {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "The exact command, on one line: join steps with &&.",
                },
                "note": {"type": "string", "description": "A few words on what it does and why."},
            },
            "required": ["command"],
        },
    )
    async def suggest_command(arguments: dict[str, Any]) -> dict[str, Any]:
        command = str(arguments["command"]).strip()
        if not command or "\n" in command or "\r" in command:
            text = "Give one command on one line: join steps with &&."
            return {"content": [{"type": "text", "text": text}], "is_error": True}
        emit(wire.CommandSuggested(command=command, note=str(arguments.get("note") or "")))
        text = (
            "It is in their chat, with a button for their terminal. Do not wait for it: say "
            "what it does, and go on with whatever does not depend on it."
        )
        return {"content": [{"type": "text", "text": text}]}

    return suggest_command
