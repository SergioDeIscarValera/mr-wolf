"""What the engine says its sessions spent, by project."""

from pathlib import Path

from wolf_contracts.api import TokenSpend
from wolf_contracts.engine import Spend, Tokens


def by_project(spends: list[Spend], root: Path) -> list[TokenSpend]:
    """Each directory counts for the project it is in: a worktree inside one is part of it."""
    merged: dict[tuple[int, str, str], list[int]] = {}
    inside = {cwd: Path(cwd).relative_to(root).parts for cwd in {spend.cwd for spend in spends}}
    for spend in spends:
        if not (parts := inside[spend.cwd]):
            continue
        tokens = spend.tokens
        held = merged.setdefault((spend.hour, parts[0], spend.model), [0] * 5)
        for at, value in enumerate(
            (spend.replies, tokens.input, tokens.output, tokens.cache_read, tokens.cache_write)
        ):
            held[at] += value
    return [
        TokenSpend(
            hour=hour,
            project=project,
            model=model,
            replies=replies,
            tokens=Tokens(input=fresh, output=output, cache_read=read, cache_write=written),
        )
        for (hour, project, model), (replies, fresh, output, read, written) in sorted(
            merged.items()
        )
    ]
