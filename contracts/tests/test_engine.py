from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from wolf_contracts.engine import (
    COMMAND,
    EVENT,
    Job,
    JobOrder,
    JobReply,
    JobsAnswer,
    JobsRequest,
    Media,
    MediaShared,
    Peer,
    PeerMessage,
    PeerReply,
    PeersAnswer,
    Prompt,
    ToolResult,
    TurnFinished,
)

EVENTS = [
    {"type": "session.started", "session_id": "s1", "engine": "claude", "model": "opus"},
    {"type": "text", "text": "It's handled.", "parent": None},
    {"type": "text", "text": "Two files.", "parent": "c0"},
    {"type": "words", "text": "It's han"},
    {"type": "tool.call", "call_id": "c1", "tool": "Bash", "input": {}, "parent": None},
    {
        "type": "tool.result",
        "call_id": "c1",
        "output": "README.md",
        "is_error": False,
        "media": [],
        "parent": "c0",
    },
    {
        "type": "task.started",
        "task_id": "a1",
        "kind": "agent",
        "description": "Count the files",
        "call_id": "c0",
        "agent": "general-purpose",
    },
    {"type": "task.progress", "task_id": "a1", "activity": "Running ls", "tokens": 9, "tools": 1},
    {"type": "task.finished", "task_id": "a1", "outcome": "completed", "summary": "Two files."},
    {"type": "context", "used": 30087, "limit": 967000, "model": "opus", "parent": None},
    {"type": "permission.request", "request_id": "r1", "tool": "Bash", "input": {}},
    {"type": "command.suggested", "command": "sudo apt install jq", "note": "It needs root."},
    {"type": "prompt.taken", "prompt_id": "q1"},
    {"type": "turn.finished", "outcome": "failed", "detail": "It stopped.", "dropped": ["q2"]},
    {"type": "usage", "windows": {"five_hour": {"used": 0.3, "resets_at": 1795365000}}},
]
COMMANDS = [
    {
        "type": "prompt",
        "text": "Clean the car.",
        "media": [],
        "sender": "",
        "job": False,
        "restart": False,
        "author": "admin",
        "id": "q1",
        "queued": True,
    },
    {"type": "permission.answer", "request_id": "r1", "allow": True, "reason": None},
    {"type": "cancel", "reason": None},
]


@pytest.mark.parametrize(("adapter", "messages"), [(EVENT, EVENTS), (COMMAND, COMMANDS)])
def test_every_message_survives_the_wire(
    adapter: TypeAdapter[Any], messages: list[dict[str, Any]]
) -> None:
    for message in messages:
        assert adapter.dump_python(adapter.validate_python(message)) == message


def test_a_command_is_not_an_event() -> None:
    with pytest.raises(ValidationError):
        EVENT.validate_python(COMMANDS[0])


def test_unknown_fields_are_refused() -> None:
    with pytest.raises(ValidationError):
        EVENT.validate_python({"type": "text", "text": "Done.", "mood": "calm"})


def test_a_transcript_kept_before_sub_agents_were_told_apart_still_reads() -> None:
    kept = {"type": "tool.call", "call_id": "c1", "tool": "Bash", "input": {}}
    assert EVENT.validate_python(kept).parent is None  # type: ignore[union-attr]


def test_a_context_is_measured_against_a_size_it_can_reach() -> None:
    with pytest.raises(ValidationError):
        EVENT.validate_python({"type": "context", "used": 1, "limit": 0, "model": "opus"})


def test_a_tool_result_carries_its_media_with_bytes_or_by_id() -> None:
    handed = Media(mime="image/png", size=3, data="AAAA")
    result = ToolResult(call_id="c1", output="Took it.", media=[handed])
    assert EVENT.validate_json(result.model_dump_json()) == result
    kept = handed.model_copy(update={"data": None, "id": "m1"})
    assert kept.model_dump() == {
        "mime": "image/png",
        "name": "",
        "size": 3,
        "data": None,
        "id": "m1",
    }
    assert ToolResult(call_id="c1", output="").media == []


def test_media_travel_both_ways_with_a_prompt_and_from_the_agent() -> None:
    attached = Prompt(text="What is this?", media=[Media(mime="image/png", id="m1", size=3)])
    assert COMMAND.validate_json(attached.model_dump_json()) == attached
    assert Prompt(text="Hello.").media == []
    shared = MediaShared(media=[Media(mime="application/pdf", name="invoice.pdf", data="AAAA")])
    assert EVENT.validate_json(shared.model_dump_json()) == shared
    assert shared.model_dump()["type"] == "media"


def test_a_transcript_kept_before_prompts_could_wait_still_reads() -> None:
    kept = COMMAND.validate_json('{"type": "prompt", "text": "Hello."}')
    assert isinstance(kept, Prompt)
    assert (kept.id, kept.queued) == ("", False)
    ended = EVENT.validate_json('{"type": "turn.finished", "outcome": "completed"}')
    assert isinstance(ended, TurnFinished)
    assert ended.dropped == []


def test_a_session_asks_another_and_gets_its_answer_or_why_not() -> None:
    asked = PeerMessage(request_id="p1", to="a2", text="Is the car clean?")
    assert EVENT.validate_json(asked.model_dump_json()) == asked
    for reply in (
        PeerReply(request_id="p1", text="Spotless."),
        PeerReply(request_id="p1", text="That session is in a turn.", failed=True),
        PeersAnswer(request_id="p2", peers=[Peer(id="a2", project="car", title="Clean the seats")]),
    ):
        assert COMMAND.validate_json(reply.model_dump_json()) == reply
    assert Prompt(text="Is the car clean?", sender="Fix the tap").sender == "Fix the tap"


def test_an_agent_orders_a_job_and_is_told_what_became_of_it() -> None:
    order = JobOrder(
        request_id="j1", action="create", name="Morning", prompt="Check.", schedule="0 9 * * *"
    )
    for asked in (order, JobsRequest(request_id="j2"), JobOrder(request_id="j3", action="delete")):
        assert EVENT.validate_json(asked.model_dump_json()) == asked
    job = Job(id="a1", name="Morning", project="car", prompt="Check.", schedule="0 9 * * *")
    for reply in (
        JobsAnswer(request_id="j2", jobs=[job]),
        JobReply(request_id="j1", text="No project car.", failed=True),
    ):
        assert COMMAND.validate_json(reply.model_dump_json()) == reply
    assert (job.paused, job.next_at) == (False, None)
    with pytest.raises(ValidationError):
        JobOrder.model_validate({"request_id": "j4", "action": "run"})


def test_a_suggested_command_is_one_line() -> None:
    with pytest.raises(ValidationError):
        EVENT.validate_python({"type": "command.suggested", "command": "cd /\nrm -rf ."})
