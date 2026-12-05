import claude_agent_sdk as sdk
from claude_agent_sdk._internal.message_parser import parse_message

from wolf_agent.claude_events import models, translate, usage
from wolf_contracts import engine as wire


def result(is_error: bool, text: str | None = None) -> sdk.ResultMessage:
    return sdk.ResultMessage(
        subtype="result",
        duration_ms=1,
        duration_api_ms=1,
        is_error=is_error,
        num_turns=1,
        session_id="s1",
        result=text,
    )


def test_a_turn_becomes_contract_events() -> None:
    turn = [
        sdk.SystemMessage(subtype="init", data={"session_id": "s1", "model": "opus"}),
        sdk.AssistantMessage(
            content=[
                sdk.TextBlock(text="On it."),
                sdk.ToolUseBlock(id="c1", name="Bash", input={"command": "ls"}),
            ],
            model="opus",
        ),
        sdk.UserMessage(content=[sdk.ToolResultBlock(tool_use_id="c1", content=[{"a": 1}])]),
        result(is_error=False, text="On it."),
    ]
    assert [event for message in turn for event in translate(message)] == [
        wire.SessionStarted(session_id="s1", engine="claude", model="opus"),
        wire.Text(text="On it."),
        wire.ToolCall(call_id="c1", tool="Bash", input={"command": "ls"}),
        wire.ToolResult(call_id="c1", output='{"a": 1}'),
        wire.TurnFinished(outcome="completed"),
    ]


def result_of(content: object) -> wire.ToolResult:
    message = sdk.UserMessage(content=[sdk.ToolResultBlock(tool_use_id="c1", content=content)])  # type: ignore[arg-type]
    (event,) = translate(message)
    assert isinstance(event, wire.ToolResult)
    return event


def output_of(content: object) -> str:
    return result_of(content).output


def test_a_question_is_not_one_more_tool_in_the_transcript() -> None:
    asking = sdk.AssistantMessage(
        content=[sdk.ToolUseBlock(id="c1", name="AskUserQuestion", input={"questions": []})],
        model="opus",
    )
    assert list(translate(asking)) == []


def test_a_screenshot_travels_as_media_and_never_in_the_text() -> None:
    source = {"type": "base64", "media_type": "image/jpeg", "data": "A" * 400_000}
    taken = result_of([{"type": "text", "text": "Took it."}, {"type": "image", "source": source}])
    assert taken.output == "Took it."
    assert taken.media == [wire.Media(mime="image/jpeg", size=300_000, data="A" * 400_000)]
    assert (output_of("plain"), result_of("plain").media) == ("plain", [])
    # A document read for the model is named and left out: megabytes nobody asked to see.
    pdf = {"type": "document", "source": {"type": "base64", "data": "A" * 400_000}}
    assert output_of([{"type": "text", "text": "Read it."}, pdf]) == "Read it.\n[document, 292 KB]"
    assert output_of(None) == ""


def test_a_huge_output_keeps_its_start_and_its_end() -> None:
    output = output_of("start" + "x" * 200_000 + "end")
    assert len(output) < 51_000
    assert output.startswith("start") and output.endswith("end")
    assert "[... 150008 characters cut ...]" in output


def test_a_failed_turn_carries_its_error_and_noise_is_dropped() -> None:
    assert list(translate(result(is_error=True, text="Out of credit."))) == [
        wire.TurnFinished(outcome="failed", detail="Out of credit.")
    ]
    assert list(translate(sdk.UserMessage(content="Clean the car."))) == []


def test_a_rate_limit_becomes_the_usage_of_each_window() -> None:
    windows = {"five_hour": {"utilization": 0.3, "resetsAt": 1795365000, "status": "allowed"}}
    info = sdk.RateLimitInfo(status="allowed", raw={"unifiedWindows": windows})
    event = sdk.RateLimitEvent(rate_limit_info=info, uuid="u1", session_id="s1")
    assert list(translate(event)) == [
        wire.UsageReported(windows={"five_hour": wire.Window(used=0.3, resets_at=1795365000)})
    ]


def test_the_usage_answer_becomes_fractions_and_timestamps() -> None:
    limits = {
        "five_hour": {"utilization": 4, "resets_at": "2026-11-22T21:30:00+00:00"},
        "seven_day": {"utilization": 0, "resets_at": None},
        "seven_day_opus": None,
        "extra_usage": {"is_enabled": True, "utilization": None},
    }
    assert usage({"rate_limits_available": True, "rate_limits": limits}) == wire.UsageReported(
        windows={
            "five_hour": wire.Window(used=0.04, resets_at=1795383000),
            "seven_day": wire.Window(used=0),
        }
    )
    assert usage({"rate_limits_available": False}) is None


def test_the_models_of_the_cli_keep_their_name_and_efforts() -> None:
    listed = {
        "models": [
            {
                "value": "haiku",
                "displayName": "Haiku 5.5",
                "description": "Fastest for quick answers",
                "supportedEffortLevels": ["low", "medium"],
            },
            {"value": "claude-haiku-4-5", "displayName": "Haiku 4.5"},
        ]
    }
    assert models(listed) == [
        wire.ModelOption(
            id="haiku",
            name="Haiku 5.5",
            description="Fastest for quick answers",
            efforts=["low", "medium"],
        ),
        wire.ModelOption(id="claude-haiku-4-5", name="Haiku 4.5"),
    ]
    assert models(None) == []


def said_by_the_cli(**raw: object) -> object:
    """A system message as the CLI writes it, read by the SDK as it reads every one."""
    return parse_message({"type": "system", "uuid": "u1", "session_id": "s1", **raw})


def test_a_sub_agent_and_a_command_in_the_background_are_followed_from_start_to_end() -> None:
    # As the CLI wrote them when a turn set going one sub-agent and one command.
    told = [
        said_by_the_cli(
            subtype="task_started",
            task_id="b1",
            tool_use_id="c1",
            description="Sleep 25 seconds",
            is_backgrounded=True,
            task_type="local_bash",
        ),
        said_by_the_cli(
            subtype="task_started",
            task_id="a1",
            tool_use_id="c2",
            description="List files and count lines",
            subagent_type="general-purpose",
            task_type="local_agent",
            prompt="Run ls.",
        ),
        said_by_the_cli(
            subtype="task_progress",
            task_id="a1",
            tool_use_id="c2",
            description="Running List directory contents",
            usage={"total_tokens": 18071, "tool_uses": 1, "duration_ms": 1349},
            last_tool_name="Bash",
        ),
        said_by_the_cli(subtype="task_updated", task_id="a1", patch={"status": "completed"}),
        said_by_the_cli(
            subtype="task_notification",
            task_id="a1",
            tool_use_id="c2",
            status="completed",
            output_file="a1.output",
            summary="Found 2 files.",
        ),
        said_by_the_cli(subtype="task_updated", task_id="b1", patch={"status": "killed"}),
        said_by_the_cli(subtype="task_updated", task_id="b1", patch={"status": "running"}),
    ]
    assert [event for message in told for event in translate(message)] == [
        wire.TaskStarted(
            task_id="b1", kind="command", description="Sleep 25 seconds", call_id="c1"
        ),
        wire.TaskStarted(
            task_id="a1",
            kind="agent",
            description="List files and count lines",
            call_id="c2",
            agent="general-purpose",
        ),
        wire.TaskProgress(
            task_id="a1", activity="Running List directory contents", tokens=18071, tools=1
        ),
        wire.TaskFinished(task_id="a1", outcome="completed"),
        wire.TaskFinished(task_id="a1", outcome="completed", summary="Found 2 files."),
        wire.TaskFinished(task_id="b1", outcome="stopped"),
    ]


def test_what_a_sub_agent_says_and_does_names_the_call_that_set_it_going() -> None:
    inside = [
        sdk.AssistantMessage(
            content=[
                sdk.TextBlock(text="Counting."),
                sdk.ToolUseBlock(id="c3", name="Bash", input={"command": "ls"}),
            ],
            model="claude-haiku-5-5",
            parent_tool_use_id="c2",
        ),
        sdk.UserMessage(
            content=[sdk.ToolResultBlock(tool_use_id="c3", content="one.txt")],
            parent_tool_use_id="c2",
        ),
    ]
    assert [event for message in inside for event in translate(message)] == [
        wire.Text(text="Counting.", parent="c2"),
        wire.ToolCall(call_id="c3", tool="Bash", input={"command": "ls"}, parent="c2"),
        wire.ToolResult(call_id="c3", output="one.txt", parent="c2"),
    ]


def test_the_report_a_sub_agent_hands_back_is_what_it_says() -> None:
    report = sdk.AssistantMessage(
        content=[
            sdk.ToolUseBlock(id="c4", name="SubagentHandback", input={"message": "Two files."})
        ],
        model="claude-haiku-5-5",
        parent_tool_use_id="c2",
    )
    assert list(translate(report)) == [wire.Text(text="Two files.", parent="c2")]
