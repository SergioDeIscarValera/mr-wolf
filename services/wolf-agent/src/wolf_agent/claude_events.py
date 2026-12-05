"""Claude Agent SDK messages as contract events."""

import json
from collections.abc import Iterator
from datetime import datetime
from typing import Any, Literal

import claude_agent_sdk as sdk

from wolf_contracts import engine as wire

# The most text one tool result carries. Past it the middle goes: the start says what ran
# and the end how it finished.
LIMIT = 50_000
# The tool the CLI asks the person a question with.
QUESTION = "AskUserQuestion"
# The tool a sub-agent hands its report to its agent with: what it has to say.
HANDBACK = "SubagentHandback"
KINDS: dict[str | None, Literal["agent", "command"]] = {
    "local_agent": "agent",
    "remote_agent": "agent",
    "local_bash": "command",
}
# A task the CLI stops reports `killed` in an update and `stopped` in a notification.
ENDS: dict[str, Literal["completed", "failed", "stopped"]] = {
    "completed": "completed",
    "failed": "failed",
    "stopped": "stopped",
    "killed": "stopped",
}


def _output(content: object) -> tuple[str, list[wire.Media]]:
    """What a tool gave back: its text, bounded, and its images apart, as media.

    An image never goes into the text: a screenshot as base64 is megabytes that every reader
    of the session would receive, keep and draw.
    """
    parts: list[str] = []
    media: list[wire.Media] = []
    for block in content if isinstance(content, list) else [content]:
        match block:
            case str():
                parts.append(block)
            case {"type": "text", "text": str(text)}:
                parts.append(text)
            case {"type": "image", "source": {"data": str(data), **source}}:
                mime = str(source.get("media_type") or "image/png")
                media.append(wire.Media(mime=mime, size=len(data) * 3 // 4, data=data))
            case {"type": str(kind), "source": {"data": str(data)}}:
                # A document the tool read for the model: the person does not need it back.
                parts.append(f"[{kind}, {len(data) * 3 // 4 // 1024} KB]")
            case None:
                pass
            case _:
                parts.append(json.dumps(block))
    text = "\n".join(parts)
    if len(text) > LIMIT:
        cut, half = len(text) - LIMIT, LIMIT // 2
        text = f"{text[:half]}\n[... {cut} characters cut ...]\n{text[-half:]}"
    return text, media


def translate(message: object) -> Iterator[wire.Event]:
    match message:
        case sdk.SystemMessage(subtype="init", data=data):
            yield wire.SessionStarted(
                session_id=data["session_id"], engine="claude", model=data["model"]
            )
        case sdk.TaskStartedMessage(task_id=task_id, description=description) as started:
            yield wire.TaskStarted(
                task_id=task_id,
                kind=KINDS.get(started.task_type, "other"),
                description=description,
                call_id=started.tool_use_id,
                agent=started.data.get("subagent_type") or "",
            )
        case sdk.TaskProgressMessage(task_id=task_id, description=activity, usage=spent):
            yield wire.TaskProgress(
                task_id=task_id,
                activity=activity,
                tokens=spent["total_tokens"],
                tools=spent["tool_uses"],
            )
        case sdk.TaskNotificationMessage(task_id=task_id, status=status, summary=summary):
            yield wire.TaskFinished(task_id=task_id, outcome=ENDS[status], summary=summary)
        case sdk.TaskUpdatedMessage(task_id=task_id, status=status) if status in ENDS:
            yield wire.TaskFinished(task_id=task_id, outcome=ENDS[status])
        case sdk.AssistantMessage(content=blocks, parent_tool_use_id=parent):
            for block in blocks:
                match block:
                    case sdk.TextBlock(text=text):
                        yield wire.Text(text=text, parent=parent)
                    case sdk.ToolUseBlock(name=tool) if tool == QUESTION:
                        # A question reaches the person as a `question.request`, not as a tool.
                        pass
                    case sdk.ToolUseBlock(name=tool, input={"message": str(report)}) if (
                        tool == HANDBACK
                    ):
                        yield wire.Text(text=report, parent=parent)
                    case sdk.ToolUseBlock(id=call_id, name=tool, input=tool_input):
                        yield wire.ToolCall(
                            call_id=call_id, tool=tool, input=tool_input, parent=parent
                        )
        case sdk.UserMessage(content=list() as blocks, parent_tool_use_id=parent):
            for block in blocks:
                if isinstance(block, sdk.ToolResultBlock):
                    output, media = _output(block.content)
                    yield wire.ToolResult(
                        call_id=block.tool_use_id,
                        output=output,
                        media=media,
                        is_error=bool(block.is_error),
                        parent=parent,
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


def usage(reply: dict[str, Any]) -> wire.UsageReported | None:
    """The answer of the CLI to `get_usage`, which gives percentages and dates."""
    if not reply.get("rate_limits_available"):
        return None
    windows = {}
    for name, window in reply["rate_limits"].items():
        if isinstance(window, dict) and window.get("utilization") is not None:
            resets_at = window.get("resets_at")
            windows[name] = wire.Window(
                used=window["utilization"] / 100,
                resets_at=resets_at and int(datetime.fromisoformat(resets_at).timestamp()),
            )
    return wire.UsageReported(windows=windows)


def models(info: dict[str, Any] | None) -> list[wire.ModelOption]:
    """The models the CLI lists when a client connects."""
    return [
        wire.ModelOption(
            id=model["value"],
            name=model.get("displayName", model["value"]),
            description=model.get("description", ""),
            efforts=model.get("supportedEffortLevels", []),
        )
        for model in (info or {}).get("models", [])
    ]
