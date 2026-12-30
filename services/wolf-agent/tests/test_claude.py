import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import claude_agent_sdk as sdk
import pytest
from claude_agent_sdk.types import McpStdioServerConfig

from wolf_agent import claude
from wolf_agent.claude import ClaudeEngine, ClaudeSession
from wolf_agent.claude_context import Limits
from wolf_agent.coauthor import git_env
from wolf_agent.engine import MARK, Browser, Engine, EngineError, Rewind, SessionSpec
from wolf_contracts import engine as wire

INIT = sdk.SystemMessage(subtype="init", data={"session_id": "s1", "model": "opus"})
SPEC = SessionSpec(cwd=Path("/srv/project"), instructions="Be brief.", model="haiku", effort="low")
# The end of a turn the CLI began on its own: it names no prompt.
DONE = sdk.ResultMessage(
    subtype="result", duration_ms=1, duration_api_ms=1, is_error=False, num_turns=1, session_id="s1"
)


# Every session has the CLI echo each prompt as it takes it in.
REPLAYED = {"replay-user-messages": None}


def says(text: str) -> sdk.AssistantMessage:
    return sdk.AssistantMessage(content=[sdk.TextBlock(text=text)], model="opus")


class FakeClient:
    """Stands in for the SDK client: replays a script, records what it is told."""

    def __init__(self, options: sdk.ClaudeAgentOptions) -> None:
        self.options = options
        self.script: list[Any] = []
        self.interrupted = asyncio.Event()
        self.prompted = asyncio.Event()
        self.decision: Any = None
        self.gone: Exception | None = None
        self.uuids: list[str] = []
        self.asked = asyncio.Event()
        self.context: Any = {"model": "opus", "isAutoCompactEnabled": False, "maxTokens": 10**6}
        self.rewound: list[str] = []
        self.connected = False
        self.ends = asyncio.Event()
        self.ends.set()

    async def connect(self) -> None:
        if self.script and isinstance(self.script[0], Exception):
            raise self.script[0]
        self.connected = True

    async def disconnect(self) -> None:
        await self.ends.wait()
        self.connected = False

    async def rewind_files(self, user_message_id: str) -> None:
        self.rewound.append(user_message_id)

    async def query(self, prompt: Any) -> None:
        if self.gone is not None:
            raise self.gone
        self.uuids += [said["uuid"] async for said in prompt]
        self.asked.set()
        self.prompted.set()

    async def interrupt(self) -> None:
        self.interrupted.set()

    async def get_context_usage(self) -> dict[str, Any]:
        if isinstance(self.context, Exception):
            raise self.context
        return self.context  # type: ignore[no-any-return]

    async def receive_messages(self) -> AsyncIterator[Any]:
        """Everything the CLI says: the script, once the first prompt is in, then silence."""
        await self.prompted.wait()
        for step in self.script:
            if isinstance(step, Exception):
                raise step
            yield await step(self) if callable(step) else step
        await asyncio.Event().wait()


async def replied(client: FakeClient) -> sdk.ResultMessage:
    """The end of the turn that answered the last prompt, which names it."""
    await client.asked.wait()
    return replace(DONE, user_message_uuids=[client.uuids[-1]])


async def turn(
    script: list[Any],
    react: Callable[[ClaudeSession, wire.Event], Awaitable[None]] | None = None,
) -> tuple[list[wire.Event], FakeClient]:
    session = ClaudeSession(SPEC, client=FakeClient)  # type: ignore[arg-type]
    client: FakeClient = session._client  # type: ignore[assignment]
    client.script = script
    await session.connect()
    await session.send(wire.Prompt(text="Clean the car."))
    seen: list[wire.Event] = []
    async for event in session.events():
        seen.append(event)
        if react is not None:
            await react(session, event)
        if isinstance(event, wire.TurnFinished):
            await session.close()
    return seen, client


async def test_a_prompt_runs_a_turn_in_the_directory_with_the_instructions() -> None:
    seen, client = await turn([INIT, says("On it."), INIT, replied])
    assert seen == [
        wire.SessionStarted(session_id="s1", engine="claude", model="opus"),
        wire.Text(text="On it."),
        wire.TurnFinished(outcome="completed"),
    ]
    assert (client.options.cwd, client.options.model) == (SPEC.cwd, "haiku")
    assert client.options.effort == "low"
    assert client.options.system_prompt == {
        "type": "preset",
        "preset": "claude_code",
        "append": "Be brief.",
    }


async def test_a_close_stops_the_work_under_way_first_and_only_then() -> None:
    session = ClaudeSession(SPEC, client=FakeClient)  # type: ignore[arg-type]
    client: FakeClient = session._client  # type: ignore[assignment]
    await session.connect()
    await session.send(wire.Prompt(text="Clean the car."))
    await session.close()
    assert (client.interrupted.is_set(), client.connected) == (True, False)

    _, idle = await turn([INIT, says("On it."), replied])
    assert (idle.interrupted.is_set(), idle.connected) == (False, False)


@pytest.mark.parametrize("answer", ["never", "dead"])
async def test_a_cli_that_does_not_stop_is_closed_all_the_same(
    answer: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def interrupt() -> None:
        if answer == "dead":
            raise sdk.CLIConnectionError("gone")
        await asyncio.Event().wait()

    monkeypatch.setattr(claude, "STOPPING", 0.01)
    session = ClaudeSession(SPEC, client=FakeClient)  # type: ignore[arg-type]
    client: FakeClient = session._client  # type: ignore[assignment]
    monkeypatch.setattr(client, "interrupt", interrupt)
    await session.connect()
    await session.send(wire.Prompt(text="Clean the car."))
    await asyncio.wait_for(session.close(), 1)
    assert not client.connected


def test_a_session_gets_the_browser_only_when_its_spec_says_so() -> None:
    plain: FakeClient = ClaudeSession(SPEC, client=FakeClient)._client  # type: ignore[arg-type, assignment]
    assert (plain.options.extra_args, plain.options.permission_mode) == (REPLAYED, None)
    # Room for a message of the CLI that carries a whole file.
    assert (plain.options.max_buffer_size or 0) >= 25 * 1024 * 1024 * 4 // 3
    assert plain.options.hooks is None
    spec = SessionSpec(cwd=Path("/srv/project"), browser=Browser(), permissions="auto")
    browsing: FakeClient = ClaudeSession(spec, client=FakeClient)._client  # type: ignore[arg-type, assignment]
    assert browsing.options.extra_args == REPLAYED | {"chrome": None}
    assert browsing.options.permission_mode == "auto"
    # Any browser: nothing to hold it to. One by its device: held to it.
    assert browsing.options.hooks is None
    own = SessionSpec(cwd=Path("/srv/project"), browser=Browser("server", "072d"))
    held: FakeClient = ClaudeSession(own, client=FakeClient)._client  # type: ignore[arg-type, assignment]
    assert set(held.options.hooks or {}) == {"PreToolUse", "PostToolUseFailure"}


def test_a_session_with_a_co_author_has_git_sign_and_the_cli_stay_quiet() -> None:
    plain: FakeClient = ClaudeSession(SPEC, client=FakeClient)._client  # type: ignore[arg-type, assignment]
    assert (plain.options.env, plain.options.settings) == ({}, None)
    spec = SessionSpec(cwd=Path("/srv/project"), coauthor="Mr. Wolf <1+wolf[bot]@example.com>")
    signed: FakeClient = ClaudeSession(spec, client=FakeClient)._client  # type: ignore[arg-type, assignment]
    assert signed.options.env == git_env("Mr. Wolf <1+wolf[bot]@example.com>")
    assert json.loads(signed.options.settings or "") == {"attribution": {"commit": ""}}


def test_every_process_of_a_marked_session_carries_its_mark() -> None:
    spec = SessionSpec(cwd=Path("/srv/project"), mark="3f2a")
    marked: FakeClient = ClaudeSession(spec, client=FakeClient)._client  # type: ignore[arg-type, assignment]
    assert marked.options.env == {MARK: "3f2a"}


async def test_a_turn_that_breaks_still_ends() -> None:
    seen, _ = await turn([INIT, RuntimeError("the process died")])
    assert seen[-1] == wire.TurnFinished(outcome="failed", detail="the process died")


async def test_a_prompt_for_a_cli_that_is_gone_fails_as_an_engine_does() -> None:
    session = ClaudeSession(SPEC, client=FakeClient)  # type: ignore[arg-type]
    client: FakeClient = session._client  # type: ignore[assignment]
    client.gone = sdk.CLIConnectionError("Not connected. Call connect() first.")
    with pytest.raises(EngineError, match="Not connected"):
        await session.send(wire.Prompt(text="Clean the car."))


async def test_a_failure_carries_what_the_cli_said_and_not_the_wrapper_of_the_sdk() -> None:
    died = sdk.ProcessError("Command failed with exit code 1", exit_code=1)
    session = ClaudeSession(SPEC, client=FakeClient)  # type: ignore[arg-type]
    client: FakeClient = session._client  # type: ignore[assignment]
    assert client.options.stderr is not None
    client.options.stderr("Temp directory is owned by uid 0.\n")
    client.script = [died]
    with pytest.raises(EngineError, match=r"^Temp directory is owned by uid 0\.$"):
        await session.connect()

    seen, _ = await turn([INIT, died])
    assert seen[-1].detail.startswith("Command failed")  # type: ignore[union-attr]


async def test_a_denied_permission_reaches_the_agent_with_its_reason() -> None:
    async def ask(client: FakeClient) -> sdk.AssistantMessage:
        assert client.options.can_use_tool is not None
        client.decision = await client.options.can_use_tool(
            "Bash", {"command": "rm -rf /"}, sdk.ToolPermissionContext()
        )
        return says("Understood.")

    async def deny(session: ClaudeSession, event: wire.Event) -> None:
        if isinstance(event, wire.PermissionRequest):
            await session.send(
                wire.PermissionAnswer(request_id=event.request_id, allow=False, reason="No.")
            )

    _, client = await turn([ask, replied], deny)
    assert client.decision == sdk.PermissionResultDeny(message="No.")


async def test_a_question_of_the_agent_reaches_the_person_and_its_answer_the_agent() -> None:
    asked = {
        "questions": [
            {
                "question": "Cans or bottles?",
                "header": "Format",
                "options": [{"label": "Cans", "description": "Pack of 12"}, {"label": "Bottles"}],
                "multiSelect": False,
            }
        ]
    }

    async def ask(client: FakeClient) -> sdk.AssistantMessage:
        assert client.options.can_use_tool is not None
        client.decision = await client.options.can_use_tool(
            "AskUserQuestion", asked, sdk.ToolPermissionContext()
        )
        return says("Cans it is.")

    async def answer(session: ClaudeSession, event: wire.Event) -> None:
        if isinstance(event, wire.QuestionRequest):
            choice = {event.questions[0].question: event.questions[0].options[0].label}
            await session.send(wire.QuestionAnswer(request_id=event.request_id, answers=choice))

    seen, client = await turn([ask, replied], answer)
    question = next(event for event in seen if isinstance(event, wire.QuestionRequest))
    assert question.questions == [
        wire.Question(
            question="Cans or bottles?",
            header="Format",
            options=[
                wire.Choice(label="Cans", description="Pack of 12"),
                wire.Choice(label="Bottles"),
            ],
        )
    ]
    assert not any(isinstance(event, wire.PermissionRequest) for event in seen)
    assert client.decision == sdk.PermissionResultAllow(
        updated_input={**asked, "answers": {"Cans or bottles?": "Cans"}}
    )


async def test_the_session_brings_its_own_tools_and_drops_the_messaging_of_the_cli() -> None:
    client: FakeClient = ClaudeSession(SPEC, client=FakeClient)._client  # type: ignore[arg-type, assignment]
    assert "wolf" in client.options.mcp_servers  # type: ignore[operator]
    assert client.options.disallowed_tools == ["SendMessage", "ListAgents"]


async def test_a_tool_server_of_the_user_takes_no_place_of_ours() -> None:
    theirs = McpStdioServerConfig(command="theirs")
    session = ClaudeSession(SPEC, client=FakeClient, servers={"scale": theirs, "wolf": theirs})  # type: ignore[arg-type]
    servers = cast(dict[str, Any], session._options.mcp_servers)
    assert servers["scale"] == theirs
    assert servers["wolf"]["type"] == "sdk"


async def test_a_turn_the_cli_begins_on_its_own_is_read_when_it_happens() -> None:
    session = ClaudeSession(SPEC, client=FakeClient)  # type: ignore[arg-type]
    client: FakeClient = session._client  # type: ignore[assignment]
    # The answer to the prompt, then, with nobody asking, what a background task left to say.
    client.script = [INIT, says("Started."), replied, INIT, says("The task ended."), DONE]
    await session.connect()
    await session.send(wire.Prompt(text="Run it in the background."))
    events = session.events()
    seen = [await anext(events) for _ in range(5)]
    assert seen == [
        wire.SessionStarted(session_id="s1", engine="claude", model="opus"),
        wire.Text(text="Started."),
        wire.TurnFinished(outcome="completed"),
        wire.Text(text="The task ended."),
        wire.TurnFinished(outcome="completed"),
    ]
    await session.close()


async def test_a_prompt_sent_while_the_cli_works_alone_ends_with_its_own_answer() -> None:
    session = ClaudeSession(SPEC, client=FakeClient)  # type: ignore[arg-type]
    client: FakeClient = session._client  # type: ignore[assignment]
    sent = asyncio.Event()

    async def prompted(_client: FakeClient) -> sdk.ResultMessage:
        # The CLI was in a turn of its own when the prompt came: that turn ends first.
        await sent.wait()
        return DONE

    client.script = [says("Checking the task."), prompted, says("Clean."), replied]
    await session.connect()
    client.prompted.set()
    events = session.events()
    assert await anext(events) == wire.Text(text="Checking the task.")
    await session.send(wire.Prompt(text="Is the car clean?"))
    sent.set()
    # One end of turn, after the answer: the end of the other is not mistaken for it.
    assert [await anext(events), await anext(events)] == [
        wire.Text(text="Clean."),
        wire.TurnFinished(outcome="completed"),
    ]
    await session.close()


async def test_a_sub_agent_still_working_after_its_turn_takes_no_end_from_the_next_prompt() -> None:
    session = ClaudeSession(SPEC, client=FakeClient)  # type: ignore[arg-type]
    client: FakeClient = session._client  # type: ignore[assignment]
    asked = asyncio.Event()

    async def answered(_client: FakeClient) -> sdk.AssistantMessage:
        await asked.wait()
        return says("Clean.")

    inside = sdk.AssistantMessage(
        content=[sdk.TextBlock(text="Counting.")], model="haiku", parent_tool_use_id="c2"
    )
    client.script = [says("Started."), DONE, inside, answered, replied]
    await session.connect()
    client.prompted.set()
    events = session.events()
    assert [await anext(events) for _ in range(3)] == [
        wire.Text(text="Started."),
        wire.TurnFinished(outcome="completed"),
        wire.Text(text="Counting.", parent="c2"),
    ]
    await session.send(wire.Prompt(text="Is the car clean?"))
    asked.set()
    # Its end is not taken for the end of a turn of the CLI that never began.
    assert [await asyncio.wait_for(anext(events), 1) for _ in range(2)] == [
        wire.Text(text="Clean."),
        wire.TurnFinished(outcome="completed"),
    ]
    await session.close()


def replies(model: str, tokens: int, parent: str | None = None) -> sdk.AssistantMessage:
    return sdk.AssistantMessage(
        content=[sdk.TextBlock(text="...")],
        model=model,
        parent_tool_use_id=parent,
        usage={"input_tokens": 2, "cache_read_input_tokens": tokens - 12, "output_tokens": 10},
    )


async def test_each_agent_says_how_full_its_context_is_against_the_limit_of_its_model() -> None:
    windows = {
        "opus": {"isAutoCompactEnabled": True, "autoCompactThreshold": 967_000, "maxTokens": 10**6},
        "haiku-4": {"isAutoCompactEnabled": False, "maxTokens": 200_000},
    }
    asked: list[str] = []

    async def ask(model: str) -> dict[str, Any]:
        asked.append(model)
        await asyncio.sleep(0.01)
        return windows[model]

    session = ClaudeSession(SPEC, client=FakeClient, limits=Limits(ask))  # type: ignore[arg-type]
    client: FakeClient = session._client  # type: ignore[assignment]
    client.context = {"model": "opus", **windows["opus"]}
    client.script = [
        replies("opus", 30_000),
        replies("haiku-4", 20_000, parent="c2"),
        # The same share of the same context again: nothing new to say.
        replies("opus", 30_500),
        replies("opus", 50_000),
    ]
    await session.connect()
    client.prompted.set()
    events = session.events()
    told = [await asyncio.wait_for(anext(events), 1) for _ in range(7)]

    def of(parent: str | None) -> list[wire.Event]:
        return [
            one for one in told if isinstance(one, wire.ContextReported) and one.parent == parent
        ]

    # Each agent in its own order: who is asked of the CLI first is not.
    assert of(None) == [
        wire.ContextReported(used=30_000, limit=967_000, model="opus"),
        wire.ContextReported(used=50_000, limit=967_000, model="opus"),
    ]
    assert of("c2") == [
        wire.ContextReported(used=20_000, limit=200_000, model="haiku-4", parent="c2")
    ]
    # The CLI of the session tells of its own model: only the model of the sub-agent starts one.
    assert asked == ["haiku-4"]
    await session.close()


async def test_a_notice_the_cli_had_already_dealt_with_ends_no_turn() -> None:
    session = ClaudeSession(SPEC, client=FakeClient)  # type: ignore[arg-type]
    client: FakeClient = session._client  # type: ignore[assignment]

    async def answered(client: FakeClient) -> sdk.AssistantMessage:
        await client.asked.wait()
        return says("Clean.")

    # As the CLI does when a sub-agent hands its report back and then its task ends: the
    # report starts a turn, and the notice of the end, read with it, a turn that runs nothing.
    empty = replace(DONE, num_turns=0, origin={"kind": "task-notification"})
    client.script = [says("The report is read."), DONE, empty, answered, replied]
    await session.connect()
    client.prompted.set()
    events = session.events()
    assert [await anext(events) for _ in range(2)] == [
        wire.Text(text="The report is read."),
        wire.TurnFinished(outcome="completed"),
    ]
    await session.send(wire.Prompt(text="Is the car clean?"))
    assert [await asyncio.wait_for(anext(events), 1) for _ in range(2)] == [
        wire.Text(text="Clean."),
        wire.TurnFinished(outcome="completed"),
    ]
    await session.close()


async def test_a_prompt_answered_inside_a_turn_the_cli_began_alone_ends_with_it() -> None:
    session = ClaudeSession(SPEC, client=FakeClient)  # type: ignore[arg-type]
    client: FakeClient = session._client  # type: ignore[assignment]
    sent = asyncio.Event()

    async def taken_in(_client: FakeClient) -> sdk.AssistantMessage:
        await sent.wait()
        return says("Clean.")

    # One turn, one result, for the notice it began with and the prompt it took in.
    client.script = [says("Checking the task."), taken_in, replied]
    await session.connect()
    client.prompted.set()
    events = session.events()
    assert await anext(events) == wire.Text(text="Checking the task.")
    await session.send(wire.Prompt(text="Is the car clean?"))
    sent.set()
    assert [await asyncio.wait_for(anext(events), 1) for _ in range(2)] == [
        wire.Text(text="Clean."),
        wire.TurnFinished(outcome="completed"),
    ]
    await session.close()


async def test_cancel_interrupts_and_the_turn_ends_cancelled() -> None:
    async def cancel(session: ClaudeSession, event: wire.Event) -> None:
        if isinstance(event, wire.Text):
            await session.send(wire.Cancel(reason="Over the limit."))

    async def stopped(client: FakeClient) -> sdk.ResultMessage:
        await client.interrupted.wait()
        return DONE

    seen, _ = await turn([says("Working."), stopped], cancel)
    assert seen[-1] == wire.TurnFinished(outcome="cancelled", detail="Over the limit.")


def taken(uuid: str) -> sdk.UserMessage:
    """The echo of a prompt, the moment the CLI takes it in."""
    return sdk.UserMessage(content="", uuid=uuid)


async def test_a_prompt_sent_during_a_turn_is_taken_in_and_ends_with_it() -> None:
    session = ClaudeSession(SPEC, client=FakeClient)  # type: ignore[arg-type]
    client: FakeClient = session._client  # type: ignore[assignment]
    sent = asyncio.Event()

    async def between_tools(client: FakeClient) -> sdk.UserMessage:
        await sent.wait()
        return taken(client.uuids[1])

    async def both(client: FakeClient) -> sdk.ResultMessage:
        return replace(DONE, user_message_uuids=client.uuids)

    client.script = [taken("q1"), says("Washing."), between_tools, says("Waxed too."), both]
    await session.connect()
    await session.send(wire.Prompt(text="Wash the car.", id="q1"))
    events = session.events()
    assert [await asyncio.wait_for(anext(events), 1) for _ in range(2)] == [
        wire.PromptTaken(prompt_id="q1"),
        wire.Text(text="Washing."),
    ]
    await session.send(wire.Prompt(text="Wax it too.", id="q2", queued=True))
    sent.set()
    assert [await asyncio.wait_for(anext(events), 1) for _ in range(3)] == [
        wire.PromptTaken(prompt_id="q2"),
        wire.Text(text="Waxed too."),
        wire.TurnFinished(outcome="completed"),
    ]
    assert client.uuids == ["q1", "q2"]
    await session.close()


async def test_a_cancel_ends_the_turn_and_the_prompt_behind_it_runs_to_its_own_end() -> None:
    session = ClaudeSession(SPEC, client=FakeClient)  # type: ignore[arg-type]
    client: FakeClient = session._client  # type: ignore[assignment]

    async def stopped(client: FakeClient) -> sdk.ResultMessage:
        await client.interrupted.wait()
        return replace(DONE, subtype="error_during_execution", user_message_uuids=["q1"])

    async def queued(client: FakeClient) -> sdk.UserMessage:
        return taken("q2")

    client.script = [says("Washing."), stopped, queued, says("Waxed."), replied]
    await session.connect()
    await session.send(wire.Prompt(text="Wash the car.", id="q1"))
    events = session.events()
    assert await asyncio.wait_for(anext(events), 1) == wire.Text(text="Washing.")
    await session.send(wire.Prompt(text="Wax it.", id="q2", queued=True))
    await session.send(wire.Cancel(reason="Enough washing."))
    assert [await asyncio.wait_for(anext(events), 1) for _ in range(4)] == [
        wire.TurnFinished(outcome="cancelled", detail="Enough washing."),
        wire.PromptTaken(prompt_id="q2"),
        wire.Text(text="Waxed."),
        # The cancel was for the turn before: this one ends as it ended.
        wire.TurnFinished(outcome="completed"),
    ]
    await session.close()


def said_before(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *chain: str, session: str = "engine-1"
) -> None:
    """The engine `session` said `chain`, each entry after the one before."""
    entries = [
        {
            "type": "user" if uuid.startswith("p") else "assistant",
            "uuid": uuid,
            "parentUuid": parent,
        }
        for parent, uuid in zip([None, *chain], chain, strict=False)
    ]
    # A tool that read the transcript of another conversation: its text names the prompt too.
    read = {"type": "user", "uuid": "t1", "parentUuid": chain[-1], "text": '"uuid":"p2"'}
    transcript = tmp_path / f"{session}.jsonl"
    transcript.write_text("".join(json.dumps(entry) + "\n" for entry in [*entries, read]))

    def found(session: str, cwd: object) -> Path | None:
        assert cwd == SPEC.cwd
        kept = tmp_path / f"{session}.jsonl"
        return kept if kept.exists() else None

    monkeypatch.setattr("wolf_agent.claude._transcript", found)


def branching(
    prompt: str, files: bool, earlier: tuple[str, ...] = ()
) -> tuple[ClaudeSession, list[FakeClient]]:
    opened: list[FakeClient] = []

    def client(options: sdk.ClaudeAgentOptions) -> FakeClient:
        opened.append(FakeClient(options))
        return opened[-1]

    spec = replace(SPEC, resume="engine-1", rewind=Rewind(prompt, files, earlier))
    return ClaudeSession(spec, client=client), opened  # type: ignore[arg-type]


async def test_a_session_taken_up_before_a_prompt_branches_and_puts_the_files_back_on_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    said_before(monkeypatch, tmp_path, "p1", "a1", "s1", "p2", "a2")
    session, opened = branching("p2", files=True)
    await session.connect()
    # No other process: the branch puts the files back itself, from the entry before the prompt.
    _, branch = opened
    assert (branch.options.resume, branch.options.fork_session) == ("engine-1", True)
    assert (branch.options.resume_session_at, branch.connected) == ("s1", True)
    assert branch.rewound == ["p2"]
    assert branch.options.enable_file_checkpointing
    await session.close()


async def test_a_session_taken_up_before_its_first_prompt_starts_afresh(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    said_before(monkeypatch, tmp_path, "p1", "a1")
    session, opened = branching("p1", files=False)
    await session.connect()
    _, branch = opened
    assert (branch.options.resume, branch.options.resume_session_at) == (None, None)
    assert branch.rewound == []
    await session.close()

    # With nothing before it to branch from, the conversation it was said in puts the files back.
    session, opened = branching("p1", files=True)
    await session.connect()
    _, branch, told = opened
    assert (told.options.resume, told.options.fork_session) == ("engine-1", False)
    assert (branch.options.resume, branch.rewound, told.rewound) == (None, [], ["p1"])
    await session.close()
    assert not told.connected


async def test_files_go_back_through_each_earlier_conversation_that_holds_the_prompt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # The CLI keeps the copy of a file under the prompt that first changed it: p2 here, which
    # engine-1 went back before and no longer has. engine-2 never said p1. The oldest that holds
    # it saw the files first, so it has the last word.
    said_before(monkeypatch, tmp_path, "p0", "a0", "p1", "a1", "p2", "a2", session="engine-0")
    said_before(monkeypatch, tmp_path, "p0", "a0", "p1", "a1", "p5", "a5", session="engine-3")
    said_before(monkeypatch, tmp_path, "q1", "b1", session="engine-2")
    said_before(monkeypatch, tmp_path, "p0", "a0", "p1", "a1", "p3", "a3")
    session, opened = branching(
        "p1", files=True, earlier=("engine-0", "engine-2", "engine-1", "engine-3")
    )
    await session.connect()
    _, branch, *told = opened
    assert (branch.options.resume_session_at, branch.rewound) == ("a0", ["p1"])
    assert [(one.options.resume, one.options.fork_session) for one in told] == [
        ("engine-3", False),
        ("engine-0", False),
    ]
    assert [one.rewound for one in told] == [["p1"]] * 2
    await session.close()
    assert not any(one.connected for one in told)

    # Without the files nothing is put back, and no other conversation is opened.
    session, opened = branching("p3", files=False, earlier=("engine-0",))
    await session.connect()
    assert [client.rewound for client in opened] == [[], []]
    await session.close()


async def test_a_process_that_put_the_files_back_ends_while_the_session_goes_on(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    said_before(monkeypatch, tmp_path, "p1", "a1")
    opened: list[FakeClient] = []

    def client(options: sdk.ClaudeAgentOptions) -> FakeClient:
        opened.append(FakeClient(options))
        if options.resume:
            opened[-1].ends.clear()
        return opened[-1]

    spec = replace(SPEC, resume="engine-1", rewind=Rewind("p1", files=True))
    session = ClaudeSession(spec, client=client)  # type: ignore[arg-type]
    await asyncio.wait_for(session.connect(), 1)
    told = opened[-1]
    assert (told.rewound, told.connected) == (["p1"], True)
    closing = asyncio.create_task(session.close())
    await asyncio.sleep(0)
    assert not closing.done()
    told.ends.set()
    await asyncio.wait_for(closing, 1)
    assert not told.connected


async def test_a_session_cannot_go_back_before_a_prompt_it_never_had(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    said_before(monkeypatch, tmp_path, "p1", "a1")
    session, opened = branching("p2", files=True)
    with pytest.raises(EngineError, match="not in the conversation"):
        await session.connect()
    assert [client.rewound for client in opened] == [[]]


async def test_the_models_are_asked_for_once_an_hour_however_many_want_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = 0

    async def ask(request: object) -> dict[str, Any]:
        nonlocal asked
        asked += 1
        await asyncio.sleep(0)
        # The first time the login offers none yet.
        return {"models": [{"value": "opus"}] if asked > 1 else []}

    now = 5000.0
    monkeypatch.setattr(claude, "_ask_cli", ask)
    monkeypatch.setattr(claude, "monotonic", lambda: now)
    engine = ClaudeEngine()
    assert await engine.models() == []
    listed = await asyncio.gather(*(engine.models() for _ in range(5)))
    assert [[model.id for model in one] for one in listed] == [["opus"]] * 5
    assert asked == 2
    now += claude.MODELS_FRESH + 1
    await engine.models()
    assert asked == 3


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


@pytest.mark.live
async def test_live_usage_names_the_windows_the_limits_are_set_on() -> None:
    usage = await ClaudeEngine().usage()
    assert usage is not None
    assert {"five_hour", "seven_day"} <= usage.windows.keys()


@pytest.mark.live
async def test_live_models_include_one_that_takes_an_effort() -> None:
    listed = await ClaudeEngine().models()
    assert any(model.efforts for model in listed)
