import os
import shutil
import subprocess
from pathlib import Path

import pytest

from wolf_agent.coauthor import git_env

WOLF = "Mr. Wolf <1+wolf[bot]@users.noreply.github.com>"
TRAILER = f"Co-Authored-By: {WOLF}"
GIT = shutil.which("git") or "git"


def git(repo: Path | None, *args: str, signed: bool = True) -> subprocess.CompletedProcess[str]:
    """Git as a session runs it, with no configuration of the environment it was started in."""
    env = {
        **{key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
        "GIT_AUTHOR_NAME": "Jules",
        "GIT_AUTHOR_EMAIL": "jules@example.com",
        "GIT_COMMITTER_NAME": "Jules",
        "GIT_COMMITTER_EMAIL": "jules@example.com",
        **(git_env(WOLF) if signed else {}),
    }
    where = ["-C", str(repo)] if repo else []
    return subprocess.run(  # noqa: S603
        [GIT, *where, *args], env=env, capture_output=True, text=True, check=False
    )


def message(repo: Path) -> str:
    return git(repo, "log", "-1", "--format=%B").stdout.strip()


def hook(directory: Path, name: str, body: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    repo = tmp_path / "car"
    git(None, "init", "-q", str(repo))
    return repo


def test_a_commit_of_the_session_carries_the_co_author_once(repo: Path) -> None:
    git(repo, "commit", "--allow-empty", "-m", "clean the car")
    assert message(repo) == f"clean the car\n\n{TRAILER}"
    git(repo, "commit", "--amend", "--allow-empty", "--no-edit")
    assert message(repo).count(TRAILER) == 1
    # Not the last trailer any more: still there, so not added again.
    earlier = f"clean the car\n\n{TRAILER}\nRefs: CAR-1"
    git(repo, "commit", "--amend", "--allow-empty", "-m", earlier)
    assert message(repo).count(TRAILER) == 1


def test_a_commit_outside_the_session_carries_nothing(repo: Path) -> None:
    git(repo, "commit", "--allow-empty", "-m", "clean the car", signed=False)
    assert message(repo) == "clean the car"


def test_a_repository_that_opts_out_is_left_alone(repo: Path) -> None:
    git(repo, "config", "wolf.coauthor", "false")
    git(repo, "commit", "--allow-empty", "-m", "clean the car")
    assert message(repo) == "clean the car"


def test_the_repository_hooks_still_run_and_still_refuse(repo: Path) -> None:
    # Like a linter that allows no trailers: it sees the message with the co-author in it.
    hook(repo / ".git" / "hooks", "commit-msg", 'grep -q Co-Authored-By "$1" && exit 1; exit 0')
    refused = git(repo, "commit", "--allow-empty", "-m", "clean the car")
    assert refused.returncode != 0
    assert git(repo, "rev-parse", "HEAD").returncode != 0


def test_hooks_kept_where_the_repository_points_run_with_their_arguments_and_input(
    repo: Path, tmp_path: Path
) -> None:
    git(repo, "config", "core.hooksPath", ".husky")
    hook(repo / ".husky", "prepare-commit-msg", 'printf "\\nRefs: CAR-1\\n" >> "$1"')
    hook(repo / ".husky", "pre-push", f'echo "$1" > {tmp_path}/remote; cat > {tmp_path}/pushed')
    git(repo, "commit", "--allow-empty", "-m", "clean the car")
    assert message(repo) == f"clean the car\n\nRefs: CAR-1\n{TRAILER}"
    git(None, "init", "-q", "--bare", str(tmp_path / "origin"))
    git(repo, "remote", "add", "origin", str(tmp_path / "origin"))
    assert git(repo, "push", "-q", "origin", "HEAD:refs/heads/main").returncode == 0
    assert (tmp_path / "remote").read_text().strip() == "origin"
    assert "refs/heads/main" in (tmp_path / "pushed").read_text()
