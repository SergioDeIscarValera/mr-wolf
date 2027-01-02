"""What is said in a session, in as many words as there is room for away from its chat."""

from typing import Any

from wolf_contracts.api import SaidKind
from wolf_contracts.engine import (
    Message,
    PermissionRequest,
    Prompt,
    QuestionRequest,
    Text,
    TurnFinished,
)

# As much as a phone shows of a notice, and well under what a push may carry.
SHORT = 240
MARKS = str.maketrans("", "", "*`#>")


def shortened(text: str) -> str:
    """The start of what was said, with no marks of Markdown, cut at a word."""
    plain = " ".join(text.translate(MARKS).split())
    return plain if len(plain) <= SHORT else plain[:SHORT].rsplit(" ", 1)[0] + "…"


def wanted(request: PermissionRequest) -> str:
    """What a tool asks leave for: the first thing it was given, a command or a file."""
    given: dict[str, Any] = request.input
    first = next((value for value in given.values() if isinstance(value, str)), "")
    return f"{request.tool}: {first}" if first else request.tool


def gist(event: Message) -> tuple[SaidKind, str] | None:
    """What an event says to whoever reads the session, whole. None when it is only work."""
    match event:
        case Prompt(text=text, media=media):
            return "prompt", text or ", ".join(each.name for each in media)
        case Text(text=text, parent=None):
            return "answer", text
        case QuestionRequest(questions=[first, *_]):
            return "question", first.question
        case PermissionRequest():
            return "question", wanted(event)
        case TurnFinished(outcome=outcome, detail=str(detail)) if outcome != "completed":
            return "failure", detail
    return None
