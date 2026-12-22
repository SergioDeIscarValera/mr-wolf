"""What the CLI leaves on disk of the sessions of one directory, and how it is erased."""

import os
import shutil
from pathlib import Path

import claude_agent_sdk as sdk


def scratch_root() -> Path:
    # The CLI goes to /tmp whatever TMPDIR says, so `tempfile` would look elsewhere.
    root = os.environ.get("CLAUDE_CODE_TMPDIR") or "/tmp"  # noqa: S108
    return Path(root) / f"claude-{os.getuid()}"


def _remove(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)


def erase(cwd: Path, transcripts: Path, scratch: Path) -> None:
    """The transcripts go last: they name the rest, for another try to find when one is cut."""
    key = sdk.project_key_for_directory(cwd)
    kept = transcripts / key
    for transcript in kept.glob("*.jsonl"):
        # Copies of changed files, the environment and the like, each named by the session.
        for trace in transcripts.parent.glob(f"*/{transcript.stem}*"):
            _remove(trace)
    _remove(scratch / key)
    _remove(kept)
