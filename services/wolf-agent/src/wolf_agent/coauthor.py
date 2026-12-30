"""Who git and the GitHub CLI act for in a session: its author, its account and its co-author."""

from pathlib import Path

HOOKS = Path(__file__).parent / "git_hooks"
# What a directory of `SessionSpec.acting` holds: a file of git configuration, and the
# directory where the GitHub CLI keeps its login.
GIT_CONFIG, GH_CONFIG = "gitconfig", "gh"


def git_env(coauthor: str | None = None, acting: Path | None = None) -> dict[str, str]:
    """Configuration seen by the session's processes alone, over that of the repository.

    With a co-author, hooks that run each repository's own and then add the trailer: a
    repository opts out with `wolf.coauthor` set to false. With `acting`, whoever that directory
    names: it is read each time git runs, so it may name another between two turns."""
    config: list[tuple[str, str]] = []
    if coauthor:
        config += [("core.hooksPath", str(HOOKS)), ("wolf.trailer", f"Co-Authored-By: {coauthor}")]
    if acting:
        config.append(("include.path", str(acting / GIT_CONFIG)))
    if not config:
        return {}
    env = {"GIT_CONFIG_COUNT": str(len(config))}
    for at, (key, value) in enumerate(config):
        env |= {f"GIT_CONFIG_KEY_{at}": key, f"GIT_CONFIG_VALUE_{at}": value}
    return env | ({"GH_CONFIG_DIR": str(acting / GH_CONFIG)} if acting else {})
