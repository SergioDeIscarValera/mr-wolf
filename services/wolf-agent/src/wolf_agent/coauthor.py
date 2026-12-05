"""The co-author git writes into every commit a session makes, whatever makes it."""

from pathlib import Path

HOOKS = Path(__file__).parent / "git_hooks"


def git_env(coauthor: str) -> dict[str, str]:
    """Git configuration seen by the session's processes alone: hooks of its own that run each
    repository's hooks and then add the trailer. A repository opts out with `wolf.coauthor`
    set to false."""
    return {
        "GIT_CONFIG_COUNT": "2",
        "GIT_CONFIG_KEY_0": "core.hooksPath",
        "GIT_CONFIG_VALUE_0": str(HOOKS),
        "GIT_CONFIG_KEY_1": "wolf.trailer",
        "GIT_CONFIG_VALUE_1": f"Co-Authored-By: {coauthor}",
    }
