"""Claude Code as an engine, on the login of the machine it runs on."""

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import Any
from uuid import uuid4

import claude_agent_sdk as sdk

from wolf_agent.claude_events import models, translate, usage
from wolf_agent.engine import Engine, Session, SessionSpec
from wolf_contracts import engine as wire


class ClaudeSession(Session):
    def __init__(
        self,
        spec: SessionSpec,
        client: Callable[[sdk.ClaudeAgentOptions], sdk.ClaudeSDKClient] = sdk.ClaudeSDKClient,
    ) -> None:
        self._events: asyncio.Queue[wire.Event | None] = asyncio.Queue()
        self._pending: dict[str, asyncio.Future[wire.PermissionAnswer]] = {}
        self._turn: asyncio.Task[None] | None = None
        self._started = False
        self._cancel: wire.Cancel | None = None
        self._client = client(
            sdk.ClaudeAgentOptions(
                cwd=spec.cwd,
                resume=spec.resume,
                model=spec.model,
                effort=spec.effort,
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
                self._cancel = None
                await self._client.query(text)
                self._turn = asyncio.create_task(self._run_turn())
            case wire.PermissionAnswer(request_id=request_id):
                self._pending.pop(request_id).set_result(command)
            case wire.Cancel():
                self._cancel = command
                await self._client.interrupt()

    async def close(self) -> None:
        if self._turn is not None:
            self._turn.cancel()
        await self._client.disconnect()
        self._events.put_nowait(None)

    async def _run_turn(self) -> None:
        try:
            async for message in self._client.receive_response():
                for event in translate(message):
                    self._emit(event)
        except Exception as error:
            # Whoever listens must always see the turn end.
            self._emit(wire.TurnFinished(outcome="failed", detail=str(error)))

    async def _ask(
        self, tool: str, tool_input: dict[str, Any], _context: sdk.ToolPermissionContext
    ) -> sdk.PermissionResultAllow | sdk.PermissionResultDeny:
        request_id = uuid4().hex
        answer = self._pending[request_id] = asyncio.get_running_loop().create_future()
        self._emit(wire.PermissionRequest(request_id=request_id, tool=tool, input=tool_input))
        reply = await answer
        if reply.allow:
            return sdk.PermissionResultAllow()
        return sdk.PermissionResultDeny(message=reply.reason or "Denied by the user.")

    def _emit(self, event: wire.Event) -> None:
        if isinstance(event, wire.SessionStarted):
            if self._started:
                return
            self._started = True
        if isinstance(event, wire.TurnFinished) and self._cancel is not None:
            event = wire.TurnFinished(outcome="cancelled", detail=self._cancel.reason)
        self._events.put_nowait(event)


class ClaudeEngine(Engine):
    async def open(self, spec: SessionSpec) -> ClaudeSession:
        session = ClaudeSession(spec)
        await session.connect()
        return session

    async def usage(self) -> wire.UsageReported | None:
        async with sdk.ClaudeSDKClient(sdk.ClaudeAgentOptions(setting_sources=[])) as client:
            # The SDK has no public call for this request of the CLI. It spends nothing.
            reply = await client._query._send_control_request({"subtype": "get_usage"})  # type: ignore[union-attr]
        return usage(reply)

    async def models(self) -> list[wire.ModelOption]:
        async with sdk.ClaudeSDKClient(sdk.ClaudeAgentOptions(setting_sources=[])) as client:
            info = await client.get_server_info()
        return models(info)
