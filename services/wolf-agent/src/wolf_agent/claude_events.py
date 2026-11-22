"""Claude Agent SDK messages as contract events."""

import json
from collections.abc import Iterator

import claude_agent_sdk as sdk

from wolf_contracts import engine as wire


def translate(message: object) -> Iterator[wire.Event]:
    match message:
        case sdk.SystemMessage(subtype="init", data=data):
            yield wire.SessionStarted(
                session_id=data["session_id"], engine="claude", model=data["model"]
            )
        case sdk.AssistantMessage(content=blocks):
            for block in blocks:
                match block:
                    case sdk.TextBlock(text=text):
                        yield wire.Text(text=text)
                    case sdk.ToolUseBlock(id=call_id, name=tool, input=tool_input):
                        yield wire.ToolCall(call_id=call_id, tool=tool, input=tool_input)
        case sdk.UserMessage(content=list() as blocks):
            for block in blocks:
                if isinstance(block, sdk.ToolResultBlock):
                    output = block.content
                    yield wire.ToolResult(
                        call_id=block.tool_use_id,
                        output=output if isinstance(output, str) else json.dumps(output),
                        is_error=bool(block.is_error),
                    )
        case sdk.RateLimitEvent(rate_limit_info=info):
            # The breakdown by window is outside the fields the SDK documents.
            yield wire.UsageReported(
                windows={
                    name: wire.Window(used=window["utilization"], resets_at=window["resetsAt"])
                    for name, window in info.raw.get("unifiedWindows", {}).items()
                }
            )
        case sdk.ResultMessage(is_error=is_error, result=result):
            yield wire.TurnFinished(
                outcome="failed" if is_error else "completed",
                detail=result if is_error else None,
            )
