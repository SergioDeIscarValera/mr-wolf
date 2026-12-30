"""Claude Code as an engine, on the login of the machine it runs on."""

import asyncio
import json
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable, Collection, Mapping
from contextlib import asynccontextmanager, suppress
from dataclasses import replace
from pathlib import Path
from time import monotonic
from typing import Any, cast
from uuid import uuid4

import claude_agent_sdk as sdk
from claude_agent_sdk._internal.sessions import _resolve_session_file_path
from claude_agent_sdk.types import McpStdioServerConfig

from wolf_agent.claude_browser import pinned
from wolf_agent.claude_context import Limits, filled
from wolf_agent.claude_events import QUESTION, models, translate, usage
from wolf_agent.claude_files import LIMIT, Inbox, message, sender
from wolf_agent.claude_jobs import job_tools
from wolf_agent.claude_peers import NATIVE, peer_tools
from wolf_agent.claude_servers import stand_ins
from wolf_agent.claude_spending import Transcripts, transcripts_root
from wolf_agent.claude_terminal import suggester
from wolf_agent.claude_traces import erase, scratch_root
from wolf_agent.coauthor import git_env
from wolf_agent.engine import (
    MARK,
    AskedBy,
    Engine,
    EngineError,
    Rewind,
    Session,
    SessionSpec,
    unnoted,
)
from wolf_contracts import engine as wire

# The largest message read from the CLI: the largest file, as base64, with room to spare.
MESSAGE_BYTES = LIMIT * 2
# How long, in seconds, a CLI has to answer that it stopped before it is closed all the same.
STOPPING = 2.0


# How long, in seconds, the models of the login are taken for known: listing them starts a CLI.
MODELS_FRESH = 3600


class _Stderr(deque[str]):
    """The last lines the CLI wrote to stderr, which is where it says why it stopped."""

    def __init__(self) -> None:
        super().__init__(maxlen=5)

    def reason(self, error: Exception) -> str:
        return "\n".join(line.strip() for line in self if line.strip()) or str(error)

    @asynccontextmanager
    async def explained(self) -> AsyncIterator[None]:
        try:
            yield
        except sdk.ClaudeSDKError as error:
            raise EngineError(self.reason(error)) from error


async def _ask_cli[T](
    request: Callable[[sdk.ClaudeSDKClient], Awaitable[T]], model: str | None = None
) -> T:
    """One request to a CLI started for it, with no settings and no turn."""
    stderr = _Stderr()
    options = sdk.ClaudeAgentOptions(setting_sources=[], stderr=stderr.append, model=model)
    async with stderr.explained(), sdk.ClaudeSDKClient(options) as client:
        reply = await request(client)
    # A `return` inside reads to mypy as a path that may swallow the error and return nothing.
    return reply  # noqa: RET504


def _transcript(session: str, cwd: str | Path | None) -> Path | None:
    # The SDK has no public call for where the CLI keeps a conversation.
    return _resolve_session_file_path(session, str(cwd) if cwd else None)


def _follows(transcript: Path, prompt: str) -> str | None:
    """The entry of the conversation a prompt was said after: None for its first prompt.

    Read a line at a time, and only the few lines that name the prompt parsed: a long
    conversation is tens of megabytes, which the SDK reads and parses whole. Raises
    `LookupError` when it is not there.
    """
    with transcript.open(encoding="utf-8") as lines:
        for line in lines:
            if prompt in line and (entry := json.loads(line)).get("uuid") == prompt:
                return cast(str | None, entry.get("parentUuid"))
    raise LookupError(prompt)


async def _one(said: dict[str, Any]) -> AsyncIterator[dict[str, Any]]:
    yield said


def _questions(tool_input: dict[str, Any]) -> list[wire.Question]:
    return [
        wire.Question(
            question=asked["question"],
            header=asked.get("header", ""),
            options=[
                wire.Choice(label=option["label"], description=option.get("description", ""))
                for option in asked.get("options", [])
            ],
            multiple=bool(asked.get("multiSelect")),
        )
        for asked in tool_input.get("questions", [])
    ]


class ClaudeSession(Session):
    def __init__(
        self,
        spec: SessionSpec,
        client: Callable[[sdk.ClaudeAgentOptions], sdk.ClaudeSDKClient] = sdk.ClaudeSDKClient,
        limits: Limits | None = None,
        servers: Mapping[str, McpStdioServerConfig] | None = None,
    ) -> None:
        self._events: asyncio.Queue[wire.Event | None] = asyncio.Queue()
        self._limits = limits
        # The last share of its context each agent was said to fill, by the call of its
        # sub-agent: None for the agent itself.
        self._shares: dict[str | None, int] = {}
        self._gauging: set[asyncio.Task[None]] = set()
        # The processes that put files back, still ending once they did.
        self._ending: asyncio.Future[list[BaseException | None]] | None = None
        # What the session waits to be told, by the id of the request that asked for it.
        self._pending: dict[str, asyncio.Future[wire.Command]] = {}
        self._reading: asyncio.Task[None] | None = None
        # The uuids of the prompts whose turn has not ended yet, oldest first.
        self._waiting: list[str] = []
        self._started = False
        self._cancel: wire.Cancel | None = None
        self._stderr = _Stderr()
        self._inbox = Inbox()
        # The CLI has flags the SDK has no option for: the echo of each prompt as it is taken
        # in, which tells when a prompt that waited starts, and its browser extension.
        flags: dict[str, str | None] = {"replay-user-messages": None}
        if spec.browser:
            flags["chrome"] = None
        self._rewind = spec.rewind
        self._make = client
        self._options = sdk.ClaudeAgentOptions(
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
            permission_mode="auto" if spec.permissions == "auto" else None,
            stderr=self._stderr.append,
            extra_args=flags,
            # Held to its own browser, when it was given one by its device.
            hooks=pinned(spec.browser) if spec.browser and spec.browser.device else None,
            mcp_servers={**(servers or {}), "wolf": self._tools(spec)},
            disallowed_tools=NATIVE,
            # One message of the CLI carries a whole file when a tool reads one: the megabyte
            # the SDK allows by default is less than a PDF of a few pages.
            max_buffer_size=MESSAGE_BYTES,
            # Git signs the commits, so the CLI's own line, written by the model, would be a
            # second co-author.
            env=(git_env(spec.coauthor) if spec.coauthor else {})
            | ({MARK: spec.mark} if spec.mark else {}),
            settings=json.dumps({"attribution": {"commit": ""}}) if spec.coauthor else None,
            # A copy of each file before the agent changes it: what a rewind puts back.
            enable_file_checkpointing=True,
        )
        self._client = client(self._options)

    async def connect(self) -> None:
        async with self._stderr.explained():
            rewind = self._rewind
            branched = await self._branch(rewind) if rewind else False
            await self._client.connect()
            if rewind and rewind.files:
                await self._restore(rewind, branched)
        self._reading = asyncio.create_task(self._read())

    async def _branch(self, rewind: Rewind) -> bool:
        """Takes the conversation up on a branch of its own that ends before the prompt, or
        afresh before its first. Says whether it is a branch."""
        try:
            kept = await self._before(self._options.resume, rewind.prompt)
        except LookupError:
            raise EngineError(
                "That message is not in the conversation it would go back in."
            ) from None
        if kept is None:
            self._client = self._make(replace(self._options, resume=None))
            return False
        self._client = self._make(replace(self._options, fork_session=True, resume_session_at=kept))
        return True

    async def _restore(self, rewind: Rewind, branched: bool) -> None:
        """Puts the files back as they were when the prompt was said.

        The CLI keeps a copy of each file under the prompt that first changed it, but takes up a
        conversation with the copies of its own prompts only: one that went back before that
        prompt lost it. Every conversation that holds the prompt saw the files as they were then,
        so each puts back the ones it knows, the oldest last.
        """
        resume = cast(str, self._options.resume)
        if branched:
            await self._client.rewind_files(rewind.prompt)
        holding = [] if branched else [resume]
        for earlier in reversed(rewind.earlier):
            if earlier != resume and await self._holds(earlier, rewind.prompt):
                holding.append(earlier)
        told: list[sdk.ClaudeSDKClient] = []
        try:
            for session in holding:
                told.append(self._make(replace(self._options, resume=session)))
                await told[-1].connect()
                await told[-1].rewind_files(rewind.prompt)
        finally:
            # A process takes longer to end than to put the files back: none is waited for.
            self._ending = asyncio.gather(
                *(one.disconnect() for one in told), return_exceptions=True
            )

    async def _before(self, session: str | None, prompt: str) -> str | None:
        """The entry a conversation keeps before a prompt of it: None before its first."""
        transcript = (
            await asyncio.to_thread(_transcript, session, self._options.cwd) if session else None
        )
        if not transcript:
            raise LookupError(prompt)
        return await asyncio.to_thread(_follows, transcript, prompt)

    async def _holds(self, session: str, prompt: str) -> bool:
        try:
            await self._before(session, prompt)
        except LookupError:
            return False
        return True

    async def events(self) -> AsyncIterator[wire.Event]:
        while (event := await self._events.get()) is not None:
            yield event

    async def send(self, command: wire.Command) -> None:
        # A CLI that died is found out here before its reader says so.
        async with self._stderr.explained():
            await self._send(command)

    async def _send(self, command: wire.Command) -> None:
        match command:
            case wire.Prompt():
                if not self._waiting:
                    # Nothing of ours was running for a cancel to end.
                    self._cancel = None
                said = command.id or str(uuid4())
                self._waiting.append(said)
                await self._client.query(_one(message(command, self._inbox, said)))
            case (
                wire.PermissionAnswer(request_id=request_id)
                | wire.QuestionAnswer(request_id=request_id)
                | wire.PeersAnswer(request_id=request_id)
                | wire.PeerReply(request_id=request_id)
                | wire.JobsAnswer(request_id=request_id)
                | wire.JobReply(request_id=request_id)
            ):
                self._pending.pop(request_id).set_result(command)
            case wire.Cancel():
                self._cancel = command
                await self._client.interrupt()

    async def close(self) -> None:
        if self._reading is not None:
            self._reading.cancel()
        for gauging in self._gauging:
            gauging.cancel()
        if self._waiting:
            await self._stop()
        await self._client.disconnect()
        if self._ending is not None:
            await self._ending
        self._inbox.close()
        self._events.put_nowait(None)

    async def _stop(self) -> None:
        """Stops the work under way: the CLI holds a close back five seconds for it."""
        with suppress(Exception):
            async with asyncio.timeout(STOPPING):
                await self._client.interrupt()

    async def _read(self) -> None:
        """Reads everything the CLI says for as long as the session lives.

        Not only between a prompt and its answer: the CLI begins turns of its own, when a
        task it left in the background ends or something it watches changes. Read only after
        a prompt, those would wait unseen and be taken for the answer to the next one.
        """
        try:
            async for said in self._client.receive_messages():
                if isinstance(said, sdk.AssistantMessage):
                    self._gauge(said)
                if isinstance(said, sdk.UserMessage) and said.uuid in self._waiting:
                    self._emit(wire.PromptTaken(prompt_id=said.uuid))
                    continue
                if isinstance(said, sdk.ResultMessage) and not self._ends(said):
                    continue
                for event in translate(said):
                    self._emit(event)
        except Exception as error:
            # Whoever listens must always see the turn end.
            self._waiting.clear()
            self._emit(wire.TurnFinished(outcome="failed", detail=self._stderr.reason(error)))
        # The CLI is gone: nothing more will come from this session.
        self._events.put_nowait(None)

    def _ends(self, result: sdk.ResultMessage) -> bool:
        """Whether this result ends a turn anybody waits on.

        The CLI begins turns of its own, when a task it left in the background ends or a
        sub-agent reports, and may answer a prompt inside one of them: the turn of a prompt ends
        with the result that names it, and names too the prompts it took in on the way. A turn
        of its own that ran nothing, a notice it had already dealt with, ended nothing. A cancel
        ends the turn of the oldest prompt, and the ones behind it run after.
        """
        if not self._waiting:
            return result.num_turns > 0
        named = set(result.user_message_uuids or [])
        if self._cancel is not None:
            named = named or {self._waiting[0]}
        elif named.isdisjoint(self._waiting):
            return False
        self._waiting = [said for said in self._waiting if said not in named]
        return True

    def _gauge(self, said: sdk.AssistantMessage) -> None:
        """Says how full the context of whoever replied is, when its share of it changed."""
        used = filled(said.usage or {})
        if self._limits is None or not used:
            return
        limits, parent = self._limits, said.parent_tool_use_id

        async def report() -> None:
            limit = await limits.of(said.model, None if parent else self._near)
            if limit is None or self._shares.get(parent) == (share := used * 100 // limit):
                return
            self._shares[parent] = share
            self._emit(
                wire.ContextReported(used=used, limit=limit, model=said.model, parent=parent)
            )

        gauging = asyncio.create_task(report())
        self._gauging.add(gauging)
        gauging.add_done_callback(self._gauging.discard)

    async def _near(self, _model: str) -> Mapping[str, Any]:
        return await self._client.get_context_usage()

    def _tools(self, spec: SessionSpec) -> sdk.McpSdkServerConfig:
        """What Mr. Wolf adds to the tools of the CLI: files to hand over, sessions to ask,
        jobs to schedule, and commands for the terminal of the person when they have one."""
        tools = [
            sender(spec.cwd, self._emit),
            *peer_tools(self._request),
            *job_tools(self._request),
        ]
        if spec.terminal:
            tools.append(suggester(self._emit))
        return sdk.create_sdk_mcp_server("wolf", tools=tools)

    async def _request(self, asking: Callable[[str], wire.Event]) -> wire.Command:
        """Emits the event built for a new request id and waits for the command that answers it."""
        request_id = uuid4().hex
        answer: asyncio.Future[wire.Command] = asyncio.get_running_loop().create_future()
        self._pending[request_id] = answer
        self._emit(asking(request_id))
        return await answer

    async def _ask(
        self, tool: str, tool_input: dict[str, Any], _context: sdk.ToolPermissionContext
    ) -> sdk.PermissionResultAllow | sdk.PermissionResultDeny:
        if tool == QUESTION:
            questions = _questions(tool_input)
            reply = await self._request(
                lambda request_id: wire.QuestionRequest(request_id=request_id, questions=questions)
            )
        else:
            reply = await self._request(
                lambda request_id: wire.PermissionRequest(
                    request_id=request_id, tool=tool, input=tool_input
                )
            )
        match reply:
            case wire.QuestionAnswer(answers=answers):
                # The CLI reads the answers from the input of the tool it is allowed to run.
                return sdk.PermissionResultAllow(updated_input={**tool_input, "answers": answers})
            case wire.PermissionAnswer(allow=True):
                return sdk.PermissionResultAllow()
            case wire.PermissionAnswer(reason=reason):
                return sdk.PermissionResultDeny(message=reason or "Denied by the user.")
            case _:
                return sdk.PermissionResultDeny(message="No answer came back.")

    def _emit(self, event: wire.Event) -> None:
        if isinstance(event, wire.SessionStarted):
            if self._started:
                return
            self._started = True
        if isinstance(event, wire.TurnFinished) and self._cancel is not None:
            event = wire.TurnFinished(outcome="cancelled", detail=self._cancel.reason)
            self._cancel = None
        self._events.put_nowait(event)


class ClaudeEngine(Engine):
    def __init__(
        self,
        transcripts: Path | None = None,
        scratch: Path | None = None,
        spending: Path | None = None,
        records: Path | None = None,
        eager: Collection[str] = (),
    ) -> None:
        """`spending`: the file where what the sessions spent is kept between processes.
        `records`: the directory where what the tool servers of the user say is kept, for each to
        start when a session calls it. None: they start with the session, as those named in
        `eager` do."""
        self._root, self._scratch = transcripts or transcripts_root(), scratch or scratch_root()
        self._transcripts = Transcripts(self._root, spending)
        self._records, self._eager = records, eager
        self._limits = Limits(
            lambda model: _ask_cli(lambda client: client.get_context_usage(), model)
        )
        self._models: list[wire.ModelOption] = []
        self._listed_at = 0.0
        self._listing = asyncio.Lock()

    async def open(self, spec: SessionSpec) -> ClaudeSession:
        servers = (
            await asyncio.to_thread(stand_ins, spec.cwd, self._records, self._eager)
            if self._records
            else None
        )
        session = ClaudeSession(spec, limits=self._limits, servers=servers)
        await session.connect()
        return session

    async def usage(self) -> wire.UsageReported | None:
        # The SDK has no public call for this request of the CLI. It spends nothing.
        return usage(
            await _ask_cli(
                lambda client: client._query._send_control_request({"subtype": "get_usage"})  # type: ignore[union-attr]
            )
        )

    async def models(self) -> list[wire.ModelOption]:
        async with self._listing:
            if not self._models or monotonic() - self._listed_at > MODELS_FRESH:
                self._models = models(await _ask_cli(lambda client: client.get_server_info()))
                self._listed_at = monotonic()
            return self._models

    async def spending(self, under: Path, asked_by: AskedBy = unnoted) -> list[wire.Spend]:
        return await asyncio.to_thread(self._transcripts.spending, under, asked_by)

    async def forget(self, cwd: Path) -> None:
        await asyncio.to_thread(erase, cwd, self._root, self._scratch)
