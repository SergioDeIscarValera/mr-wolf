import asyncio
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api.analytics import commits as history
from wolf_api.analytics.analyst import Analyst
from wolf_api.analytics.commits import Commits
from wolf_api.analytics.tokens import by_project
from wolf_api.app import create_app
from wolf_api.settings import COAUTHOR, Settings
from wolf_contracts.api import Analytics
from wolf_contracts.engine import Spend, Tokens

HOUR = 1796666400


def spend(cwd: Path, output: int, model: str = "claude-opus-5-5") -> Spend:
    tokens = Tokens(input=1, output=output, cache_read=100, cache_write=20)
    return Spend(cwd=str(cwd), hour=HOUR, model=model, replies=1, tokens=tokens)


GIT = shutil.which("git") or "git"


def git(repo: Path, *args: str, at: int = HOUR + 60) -> None:
    env = {
        **{key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
        "GIT_AUTHOR_NAME": "Vincent",
        "GIT_AUTHOR_EMAIL": "v@example.com",
        "GIT_COMMITTER_NAME": "Vincent",
        "GIT_COMMITTER_EMAIL": "v@example.com",
        "GIT_AUTHOR_DATE": f"@{at}",
        "GIT_COMMITTER_DATE": f"@{at}",
    }
    subprocess.run([GIT, "-C", str(repo), *args], env=env, check=True)  # noqa: S603


def commit(repo: Path, name: str, lines: int, message: str) -> None:
    (repo / name).write_text("line\n" * lines)
    git(repo, "add", name)
    git(repo, "commit", "-qm", message)


def repository(path: Path) -> Path:
    path.mkdir()
    git(path, "init", "-q")
    return path


def test_tokens_count_for_the_project_their_directory_is_in(tmp_path: Path) -> None:
    car = tmp_path / "car"
    spends = [spend(car, 10), spend(car / ".claude" / "worktrees" / "one", 5), spend(tmp_path, 9)]
    [spent] = by_project(spends, tmp_path, lambda _: "admin")
    assert (spent.project, spent.replies, spent.tokens.output, spent.tokens.cache_read) == (
        "car",
        2,
        15,
        200,
    )


def test_a_commit_mr_wolf_signed_is_told_from_a_persons(tmp_path: Path) -> None:
    repo = repository(tmp_path / "car")
    commit(repo, "a.py", 3, "feat: clean it")
    commit(repo, "b.py", 2, f"feat: dry it\n\nCo-Authored-By: {COAUTHOR}")
    commit(repo, "c.py", 4, "feat: wax it\n\nCo-authored-by: Jules <j@example.com>")
    tallies = asyncio.run(Commits(COAUTHOR).tally({"car": repo, "house": tmp_path / "house"}))
    assert [(t.hour, t.wolf, t.commits, t.added, t.removed) for t in tallies] == [
        (HOUR, False, 2, 7, 0),
        (HOUR, True, 1, 2, 0),
    ]


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, int]]:
    """Each thing git is asked, with how many commits it is given to look into."""
    asked: list[tuple[str, int]] = []
    run = history._git

    async def counted(directory: Path, *arguments: str, given: str = "") -> str:
        asked.append((arguments[0], len(given.split())))
        return await run(directory, *arguments, given=given)

    monkeypatch.setattr(history, "_git", counted)
    return asked


def test_a_history_is_listed_again_only_once_a_ref_moved_and_each_commit_weighed_once(
    tmp_path: Path, asked: list[tuple[str, int]]
) -> None:
    repo, commits = repository(tmp_path / "car"), Commits(COAUTHOR)
    commit(repo, "a.py", 1, "feat: clean it")
    asyncio.run(commits.tally({"car": repo}))
    asyncio.run(commits.tally({"car": repo}))
    assert [name for name, _ in asked].count("rev-list") == 1
    commit(repo, "b.py", 1, "feat: dry it")
    assert asyncio.run(commits.tally({"car": repo}))[0].commits == 2
    assert [given for name, given in asked if name == "log"] == [1, 1]


def test_the_commits_weighed_outlive_the_process_but_not_a_history_written_again(
    tmp_path: Path, asked: list[tuple[str, int]]
) -> None:
    repo, path = repository(tmp_path / "car"), tmp_path / "data" / "commits.json"
    commit(repo, "a.py", 1, "feat: clean it")
    commit(repo, "b.py", 2, "feat: dry it")
    first = asyncio.run(Commits(COAUTHOR, path).tally({"car": repo}))
    asked.clear()
    assert asyncio.run(Commits(COAUTHOR, path).tally({"car": repo})) == first
    assert "log" not in [name for name, _ in asked]

    (repo / "b.py").write_text("line\n" * 9)
    git(repo, "commit", "-qa", "--amend", "-m", "feat: wax it")
    [amended] = asyncio.run(Commits(COAUTHOR, path).tally({"car": repo}))
    assert (amended.commits, amended.added) == (2, 10)
    # Signed by another name, each commit is told apart again.
    [other] = asyncio.run(Commits("Vincent <v@example.com>", path).tally({"car": repo}))
    assert (other.commits, asked[-1]) == (2, ("log", 2))


def test_one_gathering_serves_every_reader_until_it_ages(tmp_path: Path) -> None:
    (tmp_path / "car").mkdir()
    engine, now = FakeEngine(), [1000.0]
    engine.spends = [spend(tmp_path / "car", 10)]
    analyst = Analyst(engine, Settings(projects_root=tmp_path), fresh=30, clock=lambda: now[0])
    first = asyncio.run(analyst.analytics())
    engine.spends.append(spend(tmp_path / "car", 5, model="claude-haiku-5-5"))
    now[0] += 29
    assert asyncio.run(analyst.analytics()) is first
    now[0] += 1
    assert len(Analytics.model_validate_json(asyncio.run(analyst.analytics())).tokens) == 2


def test_the_route_serves_what_the_sessions_did(engine: FakeEngine, tmp_path: Path) -> None:
    root, data = tmp_path / "projects", tmp_path / "data"
    (root / "car").mkdir(parents=True)
    journal = data / "sessions" / "s1"
    journal.mkdir(parents=True)
    meta = {"id": "s1", "project": "car", "model": "haiku", "title": "Clean it", "job": None}
    (journal / "meta.json").write_text(json.dumps(meta))
    frames = [
        {"seq": 1, "event": {"type": "prompt", "text": "Clean the car."}, "at": HOUR},
        {"seq": 2, "event": {"type": "turn.finished", "outcome": "completed"}, "at": HOUR + 9},
        {"seq": 3, "event": {"type": "prompt", "text": "- Wax it", "restart": True}, "at": HOUR},
        {"seq": 4, "event": {"type": "turn.finished", "outcome": "completed"}, "at": HOUR + 5},
    ]
    (journal / "frames.jsonl").write_text("".join(json.dumps(f) + "\n" for f in frames))
    engine.spends = [spend(root / "car", 10)]
    settings = Settings(projects_root=root, data_dir=data)
    with TestClient(create_app(GuardedEngine(engine, UsageGuard()), settings)) as client:
        response = client.get("/analytics")
        plain = client.get("/analytics", headers={"accept-encoding": "identity"})
    served = response.json()
    assert response.headers["content-encoding"] == "gzip"
    assert "content-encoding" not in plain.headers and plain.json() == served
    assert [(t["session"], t["seconds"], t["sender"]) for t in served["turns"]] == [
        ("s1", 9, "person"),
        ("s1", 5, "restart"),
    ]
    assert served["sessions"] == [{"id": "s1", "project": "car", "title": "Clean it", "job": False}]
    assert [t["tokens"]["output"] for t in served["tokens"]] == [10]
    assert (data / "analytics.json").is_file()


def test_a_reader_is_told_who_spends_and_not_on_what_they_do_not_reach(tmp_path: Path) -> None:
    for name in ("car", "house", "secret"):
        (tmp_path / name).mkdir()
    engine = FakeEngine()
    engine.spends = [
        spend(tmp_path / name, output).model_copy(update={"person": person})
        for name, output, person in (
            ("car", 1, "mia"),
            ("house", 10, "admin"),
            ("secret", 100, "admin"),
        )
    ]
    analyst = Analyst(engine, Settings(projects_root=tmp_path))
    whole = asyncio.run(analyst.analytics())
    told = asyncio.run(analyst.analytics(lambda project: project == "car"))
    assert b"secret" in whole and b"secret" not in told and b"house" not in told
    assert [
        (one.project, one.person, one.tokens.output)
        for one in Analytics.model_validate_json(told).tokens
    ] == [("", "admin", 110), ("car", "mia", 1)]
