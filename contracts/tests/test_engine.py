from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from wolf_contracts.engine import COMMAND, EVENT

EVENTS = [
    {"type": "session.started", "session_id": "s1", "engine": "claude", "model": "opus"},
    {"type": "text", "text": "It's handled."},
    {"type": "tool.call", "call_id": "c1", "tool": "Bash", "input": {"command": "ls"}},
    {"type": "tool.result", "call_id": "c1", "output": "README.md", "is_error": False},
    {"type": "permission.request", "request_id": "r1", "tool": "Bash", "input": {}},
    {"type": "turn.finished", "outcome": "completed", "detail": None},
    {"type": "usage", "windows": {"five_hour": {"used": 0.3, "resets_at": 1795365000}}},
]
COMMANDS = [
    {"type": "prompt", "text": "Clean the car."},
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
