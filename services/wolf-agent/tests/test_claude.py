import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Any

import claude_agent_sdk as sdk
import pytest

from wolf_agent.claude import ClaudeEngine, ClaudeSession
from wolf_agent.engine import Engine, SessionSpec
from wolf_contracts import engine as wire

INIT = sdk.SystemMessage(subtype="init", data={"session_id": "s1", "model": "opus"})
SPEC = SessionSpec(cwd=Path("/srv/project"), instructions="Be brief.")


def result(is_error: bool = False, text: str | None = None) -> sdk.ResultMessage:
    return sdk.ResultMessage(
        subtype="result",
        duration_ms=1,
        duration_api_ms=1,
        is_error=is_error,
        num_turns=1,
        session_id="s1",
        result=text,
    )


class FakeClient:
    """Stands in for the SDK client: replays a script, records what it is told."""

    def __init__(self, options: sdk.ClaudeAgentOptions) -> None:
        self.options = options
        self.script: list[Any] = []
        self.interrupted = asyncio.Event()
        self.decision: Any = None

    async def connect(self) -> None: ...

    async def disconnect(self) -> None: ...

    async def query(self, prompt: str) -> None: ...

    async def interrupt(self) -> None:
        self.interrupted.set()

    async def receive_response(self) -> AsyncIterator[Any]:
        for step in self.script:
            if isinstance(step, Exception):
                raise step
            yield await step(self) if callable(step) else step


async def turn(
    script: list[Any],
    react: Callable[[ClaudeSession, wire.Event], Awaitable[None]] | None = None,
) -> tuple[list[wire.Event], FakeClient]:
    session = ClaudeSession(SPEC, client=FakeClient)  # type: ignore[arg-type]
    client: FakeClient = session._client  # type: ignore[assignment]
    client.script = script
    await session.send(wire.Prompt(text="Clean the car."))
    seen: list[wire.Event] = []
    async for event in session.events():
        seen.append(event)
        if react is not None:
            await react(session, event)
        if isinstance(event, wire.TurnFinished):
            await session.close()
    return seen, client


async def test_a_turn_becomes_contract_events() -> None:
    seen, client = await turn(
        [
            INIT,
            sdk.AssistantMessage(
                content=[
                    sdk.TextBlock(text="On it."),
                    sdk.ToolUseBlock(id="c1", name="Bash", input={"command": "ls"}),
                ],
                model="opus",
            ),
            sdk.UserMessage(content=[sdk.ToolResultBlock(tool_use_id="c1", content="README.md")]),
            result(),
        ]
    )
    assert seen == [
        wire.SessionStarted(session_id="s1", engine="claude", model="opus"),
        wire.Text(text="On it."),
        wire.ToolCall(call_id="c1", tool="Bash", input={"command": "ls"}),
        wire.ToolResult(call_id="c1", output="README.md"),
        wire.TurnFinished(outcome="completed"),
    ]
    assert client.options.cwd == SPEC.cwd
    assert client.options.system_prompt == {
        "type": "preset",
        "preset": "claude_code",
        "append": "Be brief.",
    }


async def test_a_denied_permission_reaches_the_agent_with_its_reason() -> None:
    async def ask(client: FakeClient) -> sdk.AssistantMessage:
        assert client.options.can_use_tool is not None
        client.decision = await client.options.can_use_tool(
            "Bash", {"command": "rm -rf /"}, sdk.ToolPermissionContext()
        )
        return sdk.AssistantMessage(content=[sdk.TextBlock(text="Understood.")], model="opus")

    async def deny(session: ClaudeSession, event: wire.Event) -> None:
        if isinstance(event, wire.PermissionRequest):
            await session.send(
                wire.PermissionAnswer(request_id=event.request_id, allow=False, reason="No.")
            )

    _, client = await turn([ask, result()], deny)
    assert client.decision == sdk.PermissionResultDeny(message="No.")


async def test_cancel_interrupts_and_the_turn_ends_cancelled() -> None:
    async def cancel(session: ClaudeSession, event: wire.Event) -> None:
        if isinstance(event, wire.Text):
            await session.send(wire.Cancel())

    async def stopped(client: FakeClient) -> sdk.ResultMessage:
        await client.interrupted.wait()
        return result(is_error=True)

    working = sdk.AssistantMessage(content=[sdk.TextBlock(text="Working.")], model="opus")
    seen, _ = await turn([working, stopped], cancel)
    assert seen[-1] == wire.TurnFinished(outcome="cancelled")


async def test_a_turn_that_breaks_still_ends() -> None:
    seen, _ = await turn([INIT, RuntimeError("the process died")])
    assert seen[-1] == wire.TurnFinished(outcome="failed", detail="the process died")


@pytest.mark.live
async def test_live_turn_on_the_local_login(tmp_path: Path) -> None:
    engine: Engine = ClaudeEngine()
    session = await engine.open(SessionSpec(cwd=tmp_path))
    await session.send(wire.Prompt(text="Reply with the single word: ready"))
    seen: list[wire.Event] = []
    async for event in session.events():
        seen.append(event)
        if isinstance(event, wire.PermissionRequest):
            await session.send(wire.PermissionAnswer(request_id=event.request_id, allow=False))
        if isinstance(event, wire.TurnFinished):
            await session.close()

    assert isinstance(seen[0], wire.SessionStarted)
    assert seen[-1] == wire.TurnFinished(outcome="completed")
    assert any(isinstance(event, wire.Text) and "ready" in event.text.lower() for event in seen)
