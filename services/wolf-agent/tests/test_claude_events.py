import claude_agent_sdk as sdk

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


def output_of(content: object) -> str:
    message = sdk.UserMessage(content=[sdk.ToolResultBlock(tool_use_id="c1", content=content)])  # type: ignore[arg-type]
    (event,) = translate(message)
    assert isinstance(event, wire.ToolResult)
    return event.output


def test_a_question_is_not_one_more_tool_in_the_transcript() -> None:
    asking = sdk.AssistantMessage(
        content=[sdk.ToolUseBlock(id="c1", name="AskUserQuestion", input={"questions": []})],
        model="opus",
    )
    assert list(translate(asking)) == []


def test_a_screenshot_is_named_and_not_carried() -> None:
    picture = {"type": "image", "source": {"type": "base64", "data": "A" * 400_000}}
    assert output_of([{"type": "text", "text": "Took it."}, picture]) == "Took it.\n[image, 292 KB]"
    assert output_of("plain") == "plain"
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
