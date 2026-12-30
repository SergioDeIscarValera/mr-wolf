"""Claude Code as somebody to talk to: no setting of the machine, nothing it can write, and what it
says as it writes it."""

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import Any

import claude_agent_sdk as sdk

from wolf_agent.claude_events import translate
from wolf_agent.claude_stderr import Stderr
from wolf_agent.engine import MARK, CallSpec, Session, Tool, ToolError
from wolf_contracts import engine as wire

SERVER = "wolf"
READING = ["Read", "Grep", "Glob"]
# What a voice must never say.
SECRETS = ["Read(**/.env*)", "Read(**/*.pem)", "Read(**/*.key)"]
# All it has is this conversation: what other sessions noted would only be read again at each turn.
LEAN = {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "ENABLE_TOOL_SEARCH": "false"}


def _offered(tool: Tool) -> sdk.SdkMcpTool[Any]:
    async def run(arguments: dict[str, Any]) -> dict[str, Any]:
        try:
            text, failed = await tool.run(arguments), False
        except ToolError as error:
            text, failed = str(error), True
        return {"content": [{"type": "text", "text": text}], "is_error": failed}

    takes = {name: {"type": "string", "description": what} for name, what in tool.takes.items()}
    schema = {"type": "object", "properties": takes, "required": list(takes)}
    return sdk.tool(tool.name, tool.description, schema)(run)


class ClaudeCall(Session):
    def __init__(
        self,
        spec: CallSpec,
        client: Callable[[sdk.ClaudeAgentOptions], sdk.ClaudeSDKClient] = sdk.ClaudeSDKClient,
    ) -> None:
        self._events: asyncio.Queue[wire.Event | None] = asyncio.Queue()
        self._stderr = Stderr()
        # Set while no turn runs: the CLI would take a prompt said during one into it.
        self._free = asyncio.Event()
        self._free.set()
        self._cancel: wire.Cancel | None = None
        self._reading: asyncio.Task[None] | None = None
        self._client = client(
            sdk.ClaudeAgentOptions(
                cwd=spec.cwd,
                model=spec.model,
                effort=spec.effort,
                system_prompt=spec.instructions,
                setting_sources=[],
                strict_mcp_config=True,
                mcp_servers={
                    SERVER: sdk.create_sdk_mcp_server(SERVER, tools=list(map(_offered, spec.tools)))
                },
                add_dirs=list(spec.reads),
                tools=READING,
                # Nobody is asked for leave in a call: what is not named here, or is outside its
                # directory, is refused.
                permission_mode="dontAsk",
                allowed_tools=[f"mcp__{SERVER}__{tool.name}" for tool in spec.tools],
                disallowed_tools=SECRETS,
                include_partial_messages=True,
                stderr=self._stderr.append,
                env=LEAN | ({MARK: spec.mark} if spec.mark else {}),
            )
        )

    async def connect(self) -> None:
        async with self._stderr.explained():
            await self._client.connect()
        self._reading = asyncio.create_task(self._read())

    async def events(self) -> AsyncIterator[wire.Event]:
        while (event := await self._events.get()) is not None:
            yield event

    async def send(self, command: wire.Command) -> None:
        async with self._stderr.explained():
            match command:
                case wire.Prompt(text=text):
                    await self._free.wait()
                    self._free.clear()
                    self._cancel = None
                    await self._client.query(text)
                case wire.Cancel() if not self._free.is_set():
                    self._cancel = command
                    await self._client.interrupt()

    async def close(self) -> None:
        if self._reading is not None:
            self._reading.cancel()
        await self._client.disconnect()
        self._events.put_nowait(None)

    async def _read(self) -> None:
        try:
            async for said in self._client.receive_messages():
                for event in self._told(said):
                    self._events.put_nowait(event)
        except Exception as error:
            self._events.put_nowait(
                wire.TurnFinished(outcome="failed", detail=self._stderr.reason(error))
            )
        self._free.set()
        self._events.put_nowait(None)

    def _told(self, said: object) -> list[wire.Event]:
        match said:
            case sdk.StreamEvent(
                event={
                    "type": "content_block_delta",
                    "delta": {"type": "text_delta", "text": str(text)},
                }
            ):
                return [wire.Words(text=text)]
            case sdk.ResultMessage():
                self._free.set()
                if self._cancel is not None:
                    return [wire.TurnFinished(outcome="cancelled", detail=self._cancel.reason)]
        # Its words were told as they came.
        return [event for event in translate(said) if not isinstance(event, wire.Text)]
