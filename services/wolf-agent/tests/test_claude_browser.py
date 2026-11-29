from typing import Any

from wolf_agent.claude_browser import PREFIX, pinned
from wolf_agent.engine import Browser

OWN = Browser("server", "072d")


async def ask(hooks: dict[Any, Any], event: str, tool: str, **tool_input: str) -> str | None:
    """Why a hook stops a browser tool, or None when it does not."""
    (matcher,) = hooks[event]
    asked = {"tool_name": PREFIX + tool, "tool_input": tool_input}
    answer = await matcher.hooks[0](asked, None, None)
    decided = answer.get("hookSpecificOutput", {})
    stopped = decided.get("permissionDecision") == "deny"
    return decided["permissionDecisionReason"] if stopped else None


async def test_no_browser_tool_runs_before_the_session_selects_its_own_browser() -> None:
    hooks = pinned(OWN)
    assert await ask(hooks, "PreToolUse", "list_connected_browsers") is None
    refused = await ask(hooks, "PreToolUse", "navigate", url="https://example.com")
    assert (
        refused
        == 'Select the browser "server", device id 072d with select_browser before anything else.'
    )
    assert await ask(hooks, "PreToolUse", "select_browser", deviceId="072d") is None
    assert await ask(hooks, "PreToolUse", "navigate", url="https://example.com") is None


async def test_a_session_cannot_select_a_browser_that_is_not_its_own() -> None:
    hooks = pinned(OWN)
    refused = await ask(hooks, "PreToolUse", "select_browser", deviceId="40cc")
    assert refused == 'This session drives the browser "server", device id 072d, and no other.'
    assert await ask(hooks, "PreToolUse", "switch_browser") is not None
    assert await ask(hooks, "PreToolUse", "navigate", url="https://example.com") is not None


async def test_a_selection_that_failed_leaves_the_session_with_no_browser() -> None:
    hooks = pinned(OWN)
    await ask(hooks, "PreToolUse", "select_browser", deviceId="072d")
    # Its browser is not connected: the tool says so, and nothing may run on another.
    await ask(hooks, "PostToolUseFailure", "select_browser", deviceId="072d")
    assert await ask(hooks, "PreToolUse", "navigate", url="https://example.com") is not None


async def test_selecting_its_own_browser_is_allowed_outright_not_left_to_be_judged() -> None:
    (matcher,) = pinned(OWN)["PreToolUse"]
    asked = {"tool_name": PREFIX + "select_browser", "tool_input": {"deviceId": "072d"}}
    answer = await matcher.hooks[0](asked, None, None)  # type: ignore[arg-type]
    assert answer["hookSpecificOutput"]["permissionDecision"] == "allow"  # type: ignore[typeddict-item]
