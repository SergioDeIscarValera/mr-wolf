"""Holds a Claude session to the one browser it was given.

The browser tools of the CLI reach every browser signed in to the account, on any machine. A
session is told which one is its own, and here it is kept to it: no tool runs before that
browser is selected, and no other can be.
"""

from typing import Any, Literal

import claude_agent_sdk as sdk
from claude_agent_sdk.types import HookEvent, SyncHookJSONOutput

from wolf_agent.engine import Browser

PREFIX = "mcp__claude-in-chrome__"
LIST, SELECT = "list_connected_browsers", "select_browser"


def _decide(decision: Literal["allow", "deny"], reason: str) -> SyncHookJSONOutput:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }
    }


def pinned(browser: Browser) -> dict[HookEvent, list[sdk.HookMatcher]]:
    """The hooks that keep a session on `browser`, for the options of its client."""
    own = f'the browser "{browser.name}", device id {browser.device}'
    selected = False

    async def before(asked: Any, _tool_use: str | None, _context: Any) -> SyncHookJSONOutput:
        nonlocal selected
        tool = str(asked["tool_name"]).removeprefix(PREFIX)
        if tool == LIST:
            return {}
        if tool == SELECT:
            if asked["tool_input"].get("deviceId") != browser.device:
                return _decide("deny", f"This session drives {own}, and no other.")
            selected = True
            # Said outright: whoever set the session up gave it this browser, so picking it
            # is not something to be judged again.
            return _decide("allow", f"It is the browser of this session: {own}.")
        if not selected:
            return _decide("deny", f"Select {own} with {SELECT} before anything else.")
        return {}

    async def failed(asked: Any, _tool_use: str | None, _context: Any) -> SyncHookJSONOutput:
        nonlocal selected
        if str(asked["tool_name"]).removeprefix(PREFIX) == SELECT:
            # It is not connected: whatever browser is, is not the one of this session.
            selected = False
        return {}

    matcher = f"{PREFIX}.*"
    return {
        "PreToolUse": [sdk.HookMatcher(matcher=matcher, hooks=[before])],
        "PostToolUseFailure": [sdk.HookMatcher(matcher=matcher, hooks=[failed])],
    }
