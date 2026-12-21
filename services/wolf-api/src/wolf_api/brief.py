"""The work of the agent, cut short: a chat shows a line of each tool, and most are never opened."""

import json
from typing import Any

# How much of each text a brief frame keeps: more than the line that names the work shows.
KEPT = 300
WORK = {"tool.call": "input", "tool.result": "output"}


def _cut(said: Any) -> Any:
    match said:
        case str() if len(said) > KEPT:
            return said[:KEPT] + "…"
        case dict():
            return {name: _cut(value) for name, value in said.items()}
        case list():
            return [_cut(value) for value in said]
    return said


def brief(line: str) -> str:
    """A frame as its JSON, with the long texts of a tool call or its result cut."""
    # The type comes first in what a frame is written as: most lines are told apart unparsed.
    if len(line) <= KEPT or '"tool.' not in line[:80]:
        return line
    frame = json.loads(line)
    event = frame["event"]
    part = WORK.get(event["type"])
    if part is None or (kept := _cut(event[part])) == event[part]:
        return line
    event[part] = kept
    return json.dumps(frame | {"cut": True}, ensure_ascii=False, separators=(",", ":"))
