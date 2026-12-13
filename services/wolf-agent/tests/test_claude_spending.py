import asyncio
import json
from pathlib import Path

from wolf_agent.claude import ClaudeEngine
from wolf_agent.claude_spending import Transcripts
from wolf_contracts.engine import Spend, Tokens

ROOT = Path("/srv/projects")
CAR = str(ROOT / "car")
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
        tmp_path / "-srv-projects-car" / "s1.jsonl",
        json.dumps({"type": "user", "cwd": CAR}) + "\n",
        reply("m1"),
        reply("m2", entrypoint="cli"),
        reply("m3", cwd="/srv/projects-trial/car"),
        reply("m4", model="<synthetic>"),
    )
    assert Transcripts(tmp_path).spending(ROOT) == [spent(1, 10)]


def test_a_reply_copied_into_another_transcript_counts_once(tmp_path: Path) -> None:
    write(tmp_path / "p" / "s1.jsonl", reply("m1"), reply("m1"))
    write(tmp_path / "p" / "s2.jsonl", reply("m1"), reply("m2"))
    write(tmp_path / "p" / "s2" / "subagents" / "a1.jsonl", reply("m3", model="claude-haiku-5-5"))
    assert Transcripts(tmp_path).spending(ROOT) == [
        spent(1, 10, model="claude-haiku-5-5"),
        spent(2, 20),
    ]


def test_only_what_was_added_is_read_and_a_line_being_written_waits(tmp_path: Path) -> None:
    transcript, transcripts = tmp_path / "p" / "s1.jsonl", Transcripts(tmp_path)
    write(transcript, reply("m1"))
    assert transcripts.spending(ROOT) == [spent(1, 10)]
    whole = reply("m2")
    write(transcript, whole[:30], mode="a")
    assert transcripts.spending(ROOT) == [spent(1, 10)]
    write(transcript, whole[30:], mode="a")
    assert transcripts.spending(ROOT) == [spent(2, 20)]


def test_a_transcript_written_again_shorter_is_counted_again_from_its_start(tmp_path: Path) -> None:
    transcript, transcripts = tmp_path / "p" / "s1.jsonl", Transcripts(tmp_path)
    write(transcript, reply("m1"), reply("m2"))
    transcripts.spending(ROOT)
    write(transcript, reply("m1", output=7))
    assert transcripts.spending(ROOT) == [spent(1, 7)]


def test_the_engine_reads_them_away_from_its_loop(tmp_path: Path) -> None:
    write(tmp_path / "p" / "s1.jsonl", reply("m1"))
    engine = ClaudeEngine(transcripts=tmp_path)
    assert asyncio.run(engine.spending(ROOT)) == [spent(1, 10)]
