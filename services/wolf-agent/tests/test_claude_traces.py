from pathlib import Path

import claude_agent_sdk as sdk

from wolf_agent.claude import ClaudeEngine

GONE, KEPT = "d17eb3bd-e68b-4eef-944c-7e62f567d679", "c262ff7d-fc1f-4632-aad2-38c56020f238"


def leave(home: Path, scratch: Path, cwd: Path, session: str) -> list[Path]:
    """What the CLI writes of one session that worked in `cwd`."""
    key = sdk.project_key_for_directory(cwd)
    left = [
        home / "projects" / key / f"{session}.jsonl",
        home / "projects" / key / session / "subagents" / "agent-1.jsonl",
        home / "projects" / key / "memory" / "MEMORY.md",
        home / "file-history" / session / "a1@v1",
        home / "session-env" / session / "env",
        home / "todos" / f"{session}-agent-1.json",
        scratch / key / session / "tasks" / "t1.output",
    ]
    for path in left:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}")
    return left


async def test_a_directory_is_forgotten_whole_and_no_other_is_touched(tmp_path: Path) -> None:
    home, scratch = tmp_path / "home", tmp_path / "scratch"
    # The second name starts as the first one does.
    gone = leave(home, scratch, tmp_path / "chat-1", GONE)
    kept = leave(home, scratch, tmp_path / "chat-10", KEPT)
    engine = ClaudeEngine(home / "projects", scratch)

    await engine.forget(tmp_path / "chat-1")
    assert [path for path in gone if path.exists()] == []
    assert [path for path in kept if not path.exists()] == []


async def test_a_directory_nobody_worked_in_is_forgotten_too(tmp_path: Path) -> None:
    await ClaudeEngine(tmp_path / "projects", tmp_path / "scratch").forget(tmp_path / "chat")
