import asyncio
import json
from pathlib import Path
from typing import Any

import claude_agent_sdk as sdk
import pytest

from wolf_agent.claude import ClaudeEngine
from wolf_agent.claude_spending import Transcripts
from wolf_contracts.engine import Spend, Tokens

ROOT = Path("/srv/projects")
CAR = str(ROOT / "car")
# Where the CLI files the transcripts of that directory.
FILED = "-srv-projects-car"
# 2026-12-07 18:45:03 UTC, and the start of its hour.
AT, HOUR = "2026-12-07T18:45:03.519Z", 1796666400


def reply(
    message_id: str,
    *,
    cwd: str = CAR,
    entrypoint: str = "sdk-py",
    model: str = "claude-opus-5-5",
    output: int = 10,
    at: str = AT,
) -> str:
    entry = {
        "type": "assistant",
        "entrypoint": entrypoint,
        "cwd": cwd,
        "timestamp": at,
        "message": {
            "id": message_id,
            "model": model,
            "usage": {
                "input_tokens": 1,
                "output_tokens": output,
                "cache_read_input_tokens": 100,
                "cache_creation_input_tokens": 20,
            },
        },
    }
    return json.dumps(entry, separators=(",", ":")) + "\n"


def write(path: Path, *lines: str, mode: str = "w") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open(mode) as file:
        file.write("".join(lines))


def spent(replies: int, output: int, cwd: str = CAR, model: str = "claude-opus-5-5") -> Spend:
    return Spend(
        cwd=cwd,
        hour=HOUR,
        model=model,
        replies=replies,
        tokens=Tokens(
            input=replies, output=output, cache_read=100 * replies, cache_write=20 * replies
        ),
    )


def test_only_replies_of_sessions_the_sdk_started_in_the_directory_count(tmp_path: Path) -> None:
    write(
        tmp_path / FILED / "s1.jsonl",
        json.dumps({"type": "user", "cwd": CAR}) + "\n",
        reply("m1"),
        reply("m2", entrypoint="cli"),
        reply("m3", cwd="/srv/projects-trial/car"),
        reply("m4", model="<synthetic>"),
    )
    assert Transcripts(tmp_path).spending(ROOT) == [spent(1, 10)]


def test_a_reply_copied_into_another_transcript_counts_once(tmp_path: Path) -> None:
    write(tmp_path / FILED / "s1.jsonl", reply("m1"), reply("m1"))
    write(tmp_path / FILED / "s2.jsonl", reply("m1"), reply("m2"))
    write(tmp_path / FILED / "s2" / "subagents" / "a1.jsonl", reply("m3", model="claude-haiku-5-5"))
    assert Transcripts(tmp_path).spending(ROOT) == [
        spent(1, 10, model="claude-haiku-5-5"),
        spent(2, 20),
    ]


def test_only_what_was_added_is_read_and_a_line_being_written_waits(tmp_path: Path) -> None:
    transcript, transcripts = tmp_path / FILED / "s1.jsonl", Transcripts(tmp_path)
    write(transcript, reply("m1"))
    assert transcripts.spending(ROOT) == [spent(1, 10)]
    whole = reply("m2")
    write(transcript, whole[:30], mode="a")
    assert transcripts.spending(ROOT) == [spent(1, 10)]
    write(transcript, whole[30:], mode="a")
    assert transcripts.spending(ROOT) == [spent(2, 20)]


def test_a_transcript_written_again_shorter_is_counted_again_from_its_start(tmp_path: Path) -> None:
    transcript, transcripts = tmp_path / FILED / "s1.jsonl", Transcripts(tmp_path)
    write(transcript, reply("m1"), reply("m2"))
    transcripts.spending(ROOT)
    write(transcript, reply("m1", output=7))
    assert transcripts.spending(ROOT) == [spent(1, 7)]


def test_what_was_counted_outlives_the_process_and_its_transcripts(tmp_path: Path) -> None:
    root, kept = tmp_path / "projects", tmp_path / "data" / "spending.json"
    first, second = root / FILED / "s1.jsonl", root / FILED / "s2.jsonl"
    write(first, reply("m1"))
    write(second, reply("m2"))
    Transcripts(root, kept).spending(ROOT)
    # The CLI deletes the old ones, and goes on with the rest while nobody looks.
    first.unlink()
    write(second, reply("m2"), reply("m3"), mode="a")
    assert Transcripts(root, kept).spending(ROOT) == [spent(3, 30)]
    kept.write_text("{ cut sho")
    assert Transcripts(root, kept).spending(ROOT) == [spent(2, 20)]


def test_a_transcript_already_counted_is_not_opened_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, kept = tmp_path / "projects", tmp_path / "spending.json"
    write(root / FILED / "s1.jsonl", reply("m1"))
    write(root / "-home-elsewhere" / "s2.jsonl", reply("m2"))
    Transcripts(root, kept).spending(ROOT)
    write(root / FILED / "s3.jsonl", reply("m3"))
    opened, real = [], Path.open

    def watched(path: Path, *args: Any, **kwargs: Any) -> Any:
        opened.append(path.name)
        return real(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", watched)
    assert Transcripts(root, kept).spending(ROOT) == [spent(2, 20)]
    assert [name for name in opened if name.endswith(".jsonl")] == ["s3.jsonl"]


def test_a_directory_with_a_name_the_cli_cuts_short_is_found(tmp_path: Path) -> None:
    root = ROOT / ("long" * 60)
    deep = str(root / "car")
    write(tmp_path / sdk.project_key_for_directory(deep) / "s1.jsonl", reply("m1", cwd=deep))
    assert Transcripts(tmp_path).spending(root) == [spent(1, 10, cwd=deep)]


def test_the_engine_reads_them_away_from_its_loop(tmp_path: Path) -> None:
    write(tmp_path / FILED / "s1.jsonl", reply("m1"))
    engine = ClaudeEngine(transcripts=tmp_path)
    assert asyncio.run(engine.spending(ROOT)) == [spent(1, 10)]


def test_each_reply_counts_for_whoever_had_its_session_work_then(tmp_path: Path) -> None:
    root, kept = tmp_path / "projects", tmp_path / "spending.json"
    write(root / FILED / "s1.jsonl", reply("m1"), reply("m2", at="2026-12-07T18:50:00Z"))
    write(root / FILED / "s1" / "subagents" / "a.jsonl", reply("m3", output=7))

    def asked_by(session: str, at: float) -> str:
        assert session == "s1"
        return "mia" if at >= HOUR + 49 * 60 else "admin"

    spends = Transcripts(root, kept).spending(ROOT, asked_by)
    assert [(one.person, one.tokens.output) for one in spends] == [("admin", 17), ("mia", 10)]
    # Told once, and kept: who asks later has no say in it.
    assert Transcripts(root, kept).spending(ROOT) == spends


def test_what_was_counted_before_there_were_people_is_the_administrators(tmp_path: Path) -> None:
    kept = tmp_path / "spending.json"
    before = {"spent": {f"{HOUR} claude-opus-5-5 /srv/projects/my car": [1, 1, 10, 100, 20]}}
    kept.write_text(json.dumps({"gone.jsonl": before}))
    [spend] = Transcripts(tmp_path / "projects", kept).spending(ROOT)
    assert (spend.cwd, spend.person, spend.tokens.output) == ("/srv/projects/my car", "admin", 10)
