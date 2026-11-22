"""Claude Code as an engine, on the login of the machine it runs on."""

import asyncio
import json
from collections.abc import AsyncIterator, Callable, Iterator
from typing import Any
from uuid import uuid4

import claude_agent_sdk as sdk

from wolf_agent.engine import SessionSpec
from wolf_contracts import engine as wire


class ClaudeSession:
    def __init__(
        self,
        spec: SessionSpec,
        client: Callable[[sdk.ClaudeAgentOptions], sdk.ClaudeSDKClient] = sdk.ClaudeSDKClient,
    ) -> None:
        self._events: asyncio.Queue[wire.Event | None] = asyncio.Queue()
        self._pending: dict[str, asyncio.Future[wire.PermissionAnswer]] = {}
        self._turn: asyncio.Task[None] | None = None
        self._started = self._cancelled = False
        self._client = client(
            sdk.ClaudeAgentOptions(
                cwd=spec.cwd,
                resume=spec.resume,
                system_prompt={
                    "type": "preset",
                    "preset": "claude_code",
                    "append": spec.instructions,
                },
                # The session behaves as one started from a terminal in that directory.
                setting_sources=["user", "project", "local"],
                can_use_tool=self._ask,
            )
        )

    async def connect(self) -> None:
        await self._client.connect()

    async def events(self) -> AsyncIterator[wire.Event]:
        while (event := await self._events.get()) is not None:
            yield event

    async def send(self, command: wire.Command) -> None:
        match command:
            case wire.Prompt(text=text):
                self._cancelled = False
                await self._client.query(text)
                self._turn = asyncio.create_task(self._run_turn())
            case wire.PermissionAnswer(request_id=request_id):
                self._pending.pop(request_id).set_result(command)
            case wire.Cancel():
                self._cancelled = True
                await self._client.interrupt()

    async def close(self) -> None:
        if self._turn is not None:
            self._turn.cancel()
        await self._client.disconnect()
        self._events.put_nowait(None)

    async def _run_turn(self) -> None:
        try:
            async for message in self._client.receive_response():
                for event in self._translate(message):
                    self._events.put_nowait(event)
        except Exception as error:
            # Whoever listens must always see the turn end.
            self._events.put_nowait(wire.TurnFinished(outcome="failed", detail=str(error)))

    async def _ask(
        self, tool: str, tool_input: dict[str, Any], _context: sdk.ToolPermissionContext
    ) -> sdk.PermissionResultAllow | sdk.PermissionResultDeny:
        request_id = uuid4().hex
        answer = self._pending[request_id] = asyncio.get_running_loop().create_future()
        self._events.put_nowait(
            wire.PermissionRequest(request_id=request_id, tool=tool, input=tool_input)
        )
        reply = await answer
        if reply.allow:
            return sdk.PermissionResultAllow()
        return sdk.PermissionResultDeny(message=reply.reason or "Denied by the user.")

    def _translate(self, message: object) -> Iterator[wire.Event]:
        match message:
            case sdk.SystemMessage(subtype="init", data=data) if not self._started:
                self._started = True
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
            case sdk.ResultMessage(is_error=is_error, result=result):
                outcome = "cancelled" if self._cancelled else "failed" if is_error else "completed"
                yield wire.TurnFinished(outcome=outcome, detail=result if is_error else None)


class ClaudeEngine:
    async def open(self, spec: SessionSpec) -> ClaudeSession:
        session = ClaudeSession(spec)
        await session.connect()
        return session
