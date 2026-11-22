"""Claude Code as an engine, on the login of the machine it runs on."""

import asyncio
from collections.abc import AsyncIterator, Callable

import claude_agent_sdk as sdk

from wolf_agent.claude_events import translate
from wolf_agent.engine import Session, SessionSpec
from wolf_contracts import engine as wire


class ClaudeSession(Session):
    def __init__(
        self,
        spec: SessionSpec,
        client: Callable[[sdk.ClaudeAgentOptions], sdk.ClaudeSDKClient] = sdk.ClaudeSDKClient,
    ) -> None:
        self._events: asyncio.Queue[wire.Event | None] = asyncio.Queue()
        self._turn: asyncio.Task[None] | None = None
        self._started = False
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
                await self._client.query(text)
                self._turn = asyncio.create_task(self._run_turn())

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

    def _emit(self, event: wire.Event) -> None:
        if isinstance(event, wire.SessionStarted):
            if self._started:
                return
            self._started = True
        self._events.put_nowait(event)
