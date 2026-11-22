import pytest
from pydantic import ValidationError

from wolf_contracts.engine import EVENT

EVENTS = [
    {"type": "session.started", "session_id": "s1", "engine": "claude", "model": "opus"},
    {"type": "text", "text": "It's handled."},
    {"type": "tool.call", "call_id": "c1", "tool": "Bash", "input": {"command": "ls"}},
    {"type": "tool.result", "call_id": "c1", "output": "README.md", "is_error": False},
    {"type": "permission.request", "request_id": "r1", "tool": "Bash", "input": {}},
    {"type": "turn.finished", "outcome": "completed", "detail": None},
]


def test_every_event_survives_the_wire() -> None:
    for event in EVENTS:
        assert EVENT.dump_python(EVENT.validate_python(event)) == event


def test_unknown_fields_are_refused() -> None:
    with pytest.raises(ValidationError):
        EVENT.validate_python({"type": "text", "text": "Done.", "mood": "calm"})
