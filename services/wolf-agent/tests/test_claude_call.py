import asyncio
from collections.abc import AsyncIterator, Mapping
from pathlib import Path
from typing import Any

import claude_agent_sdk as sdk
import pytest

from wolf_agent.claude_call import ClaudeCall, _offered
from wolf_agent.engine import CallSpec, EngineError, Tool, ToolError
from wolf_contracts import engine as wire


async def look(asked: Mapping[str, Any]) -> str:
    if asked["project"] != "car":
        raise ToolError("There is no such project.")
    return "It is clean."


LOOK = Tool("look", "Looks at a project.", look, {"project": "Its name."})
SPEC = CallSpec(
    cwd=Path("/srv/car"),
    instructions="Be brief.",
    tools=(LOOK,),
    reads=(Path("/srv/boat"),),
    model="haiku",
)


def delta(text: str) -> sdk.StreamEvent:
    event = {"type": "content_block_delta", "delta": {"type": "text_delta", "text": text}}
    return sdk.StreamEvent(uuid="u", session_id="s", event=event)


def ended(is_error: bool = False) -> sdk.ResultMessage:
    return sdk.ResultMessage(
        subtype="result",
        duration_ms=1,
        duration_api_ms=1,
        is_error=is_error,
        num_turns=1,
        session_id="s",
    )


class Client:
    def __init__(self, options: sdk.ClaudeAgentOptions) -> None:
        self.options = options
        self.says: asyncio.Queue[Any] = asyncio.Queue()
        self.asked: list[str] = []
        self.interrupted = 0

    async def connect(self) -> None: ...

    async def disconnect(self) -> None: ...

    async def query(self, prompt: str) -> None:
        self.asked.append(prompt)

    async def interrupt(self) -> None:
        self.interrupted += 1

    async def receive_messages(self) -> AsyncIterator[Any]:
        while True:
            said = await self.says.get()
            if isinstance(said, Exception):
                raise said
            yield said


async def calling() -> tuple[ClaudeCall, Client]:
    call = ClaudeCall(SPEC, client=Client)  # type: ignore[arg-type]
    await call.connect()
    return call, call._client  # type: ignore[return-value]


async def told(call: ClaudeCall, count: int) -> list[wire.Event]:
    events = call.events()
    return [await anext(events) for _ in range(count)]


async def test_its_words_come_as_they_are_written_and_only_once() -> None:
    call, client = await calling()
    await call.send(wire.Prompt(text="Is it clean?"))
    whole = sdk.AssistantMessage(
        content=[
            sdk.TextBlock(text="One moment."),
            sdk.ToolUseBlock(id="c1", name="mcp__wolf__look", input={}),
        ],
        model="haiku",
    )
    for said in (delta("One mo"), delta("ment."), whole, ended()):
        client.says.put_nowait(said)
    assert await told(call, 4) == [
        wire.Words(text="One mo"),
        wire.Words(text="ment."),
        wire.ToolCall(call_id="c1", tool="mcp__wolf__look", input={}),
        wire.TurnFinished(outcome="completed"),
    ]
    await call.close()


async def test_what_is_said_after_a_cancel_waits_for_the_turn_it_cut() -> None:
    call, client = await calling()
    await call.send(wire.Cancel())
    assert client.interrupted == 0
    await call.send(wire.Prompt(text="Clean the car."))
    await call.send(wire.Cancel(reason="They broke in."))
    next_one = asyncio.create_task(call.send(wire.Prompt(text="No, the van.")))
    await asyncio.sleep(0)
    assert (client.interrupted, client.asked) == (1, ["Clean the car."])
    client.says.put_nowait(ended(is_error=True))
    await next_one
    assert client.asked == ["Clean the car.", "No, the van."]
    client.says.put_nowait(ended())
    assert await told(call, 2) == [
        wire.TurnFinished(outcome="cancelled", detail="They broke in."),
        wire.TurnFinished(outcome="completed"),
    ]
    await call.close()


async def test_a_cli_that_dies_ends_the_turn_and_the_call() -> None:
    call, client = await calling()
    await call.send(wire.Prompt(text="Is it clean?"))
    client.says.put_nowait(RuntimeError("out of memory"))
    assert [event async for event in call.events()] == [
        wire.TurnFinished(outcome="failed", detail="out of memory")
    ]


async def test_it_can_read_and_use_its_tools_and_nothing_else() -> None:
    options = (await calling())[1].options
    assert options.tools == ["Read", "Grep", "Glob"]
    assert options.add_dirs == [Path("/srv/boat")]
    assert options.allowed_tools == ["mcp__wolf__look"]
    assert (options.permission_mode, options.setting_sources) == ("dontAsk", [])


async def test_a_tool_answers_in_words_and_says_why_it_could_not() -> None:
    offered = _offered(LOOK)
    assert await offered.handler({"project": "car"}) == {
        "content": [{"type": "text", "text": "It is clean."}],
        "is_error": False,
    }
    refused = await offered.handler({"project": "van"})
    assert (refused["is_error"], refused["content"][0]["text"]) == (
        True,
        "There is no such project.",
    )


async def test_a_cli_that_does_not_start_says_why(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fails(_: Client) -> None:
        raise OSError("no login")

    monkeypatch.setattr(Client, "connect", fails)
    with pytest.raises(EngineError, match="no login"):
        await calling()
