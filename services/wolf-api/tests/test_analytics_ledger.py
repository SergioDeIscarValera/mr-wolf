import json
import shutil
from pathlib import Path
from typing import Any

from wolf_api.analytics.ledger import Ledger

HOUR = 1796666400
PR = "https://github.com/o/car/pull/7"


def frame(seq: int, event: dict[str, Any], at: float | None) -> str:
    return json.dumps({"seq": seq, "event": event, "at": at}) + "\n"


def call(call_id: str, tool: str, **given: str) -> dict[str, Any]:
    return {"type": "tool.call", "call_id": call_id, "tool": tool, "input": given}


def result(call_id: str, output: str = "", is_error: bool = False) -> dict[str, Any]:
    return {"type": "tool.result", "call_id": call_id, "output": output, "is_error": is_error}


def journal(root: Path, session: str, *frames: str, title: str | None = "Clean it") -> Path:
    directory = root / session
    directory.mkdir(parents=True, exist_ok=True)
    meta = {"id": session, "project": "car", "model": "opus", "title": title, "job": None}
    (directory / "meta.json").write_text(json.dumps(meta))
    with (directory / "frames.jsonl").open("a") as file:
        file.write("".join(frames))
    return directory


TURN = [
    frame(0, {"type": "prompt", "text": "Clean the car."}, HOUR + 10),
    frame(1, {"type": "session.started", "session_id": "e1", "model": "claude-opus-5-5"}, None),
    frame(2, call("c1", "Write", file_path="/car/seat.PY"), HOUR + 20),
    frame(3, call("c2", "Edit", file_path="/car/Makefile"), HOUR + 21),
    frame(4, call("c3", "Bash", command="gh pr create --fill"), HOUR + 22),
    frame(5, result("c1"), HOUR + 23),
    frame(6, result("c2", is_error=True), HOUR + 24),
    frame(7, result("c3", f"Opened {PR}\n"), HOUR + 25),
    frame(8, {"type": "turn.finished", "outcome": "completed"}, HOUR + 70),
]


def test_a_session_is_folded_into_its_turns_tools_files_and_pull_requests(
    tmp_path: Path,
) -> None:
    journal(tmp_path, "s1", *TURN)
    [folded] = Ledger(tmp_path).refresh()
    [turn] = folded.turns
    assert (turn.model, turn.seconds, turn.tools, turn.sender) == (
        "claude-opus-5-5",
        60,
        3,
        "person",
    )
    assert sorted((use.tool, use.calls, use.errors) for use in folded.tool_uses()) == [
        ("Bash", 1, 0),
        ("Edit", 1, 1),
        ("Write", 1, 0),
    ]
    assert sorted((f.extension, f.written, f.edited) for f in folded.file_touches()) == [
        ("", 0, 1),
        ("py", 1, 0),
    ]
    assert [pull.url for pull in folded.pulls] == [PR]
    assert {use.hour for use in folded.tool_uses()} == {HOUR}


def test_a_job_or_another_session_is_who_asked_when_it_sent_the_prompt(tmp_path: Path) -> None:
    end = {"type": "turn.finished", "outcome": "cancelled"}
    journal(
        tmp_path,
        "s1",
        frame(0, {"type": "prompt", "text": "Run.", "sender": "Nightly", "job": True}, HOUR),
        frame(1, end, HOUR + 5),
        frame(2, {"type": "prompt", "text": "Help.", "sender": "other"}, HOUR + 9),
        frame(3, end, HOUR + 12),
    )
    [folded] = Ledger(tmp_path).refresh()
    assert [(turn.sender, turn.outcome) for turn in folded.turns] == [
        ("job", "cancelled"),
        ("session", "cancelled"),
    ]


def test_only_what_a_journal_added_is_folded_and_a_turn_can_span_two_reads(
    tmp_path: Path,
) -> None:
    ledger = Ledger(tmp_path)
    journal(tmp_path, "s1", *TURN[:4])
    assert ledger.refresh()[0].turns == []
    journal(tmp_path, "s1", *TURN[4:])
    [folded] = ledger.refresh()
    assert [turn.tools for turn in folded.turns] == [3]
    assert sum(use.calls for use in folded.tool_uses()) == 3


def test_a_closed_session_keeps_its_history_across_processes(tmp_path: Path) -> None:
    sessions, kept = tmp_path / "sessions", tmp_path / "analytics.json"
    directory = journal(sessions, "s1", *TURN, title=None)
    assert len(Ledger(sessions, kept).refresh()[0].turns) == 1
    shutil.rmtree(directory)
    [folded] = Ledger(sessions, kept).refresh()
    assert (folded.session.id, folded.session.title, len(folded.turns)) == ("s1", "", 1)
    assert kept.stat().st_mode & 0o777 == 0o600


def test_a_journal_cut_back_after_a_crash_is_folded_again(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path)
    directory = journal(tmp_path, "s1", *TURN)
    ledger.refresh()
    (directory / "frames.jsonl").write_text("".join(TURN[:1]) + TURN[-1])
    [folded] = ledger.refresh()
    assert [(turn.tools, folded.pulls) for turn in folded.turns] == [(0, [])]


def test_who_had_a_session_work_changes_with_each_prompt_once_it_is_taken_in(
    tmp_path: Path,
) -> None:
    prompt = {"type": "prompt", "text": "Clean it."}
    journal(
        tmp_path,
        "s1",
        frame(0, {"type": "session.started", "session_id": "e1"}, HOUR),
        frame(1, prompt | {"author": "vincent"}, HOUR + 10),
        frame(2, prompt | {"author": "jules", "id": "p2", "queued": True}, HOUR + 20),
        frame(3, {"type": "prompt.taken", "prompt_id": "p2"}, HOUR + 30),
        frame(4, {"type": "turn.finished", "outcome": "completed"}, HOUR + 40),
    )
    ledger = Ledger(tmp_path)
    [folded] = ledger.refresh()
    asked = [ledger.person("e1", HOUR + at) for at in (5, 15, 25, 35)]
    assert asked == ["admin", "vincent", "vincent", "jules"]
    assert ledger.person("another", HOUR + 35) == "admin"
    assert [turn.person for turn in folded.turns] == ["vincent"]
