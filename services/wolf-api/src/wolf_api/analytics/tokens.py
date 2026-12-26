"""What the engine says its sessions spent, by project."""

from collections.abc import Callable, Iterable
from pathlib import Path

from wolf_contracts.api import TokenSpend
from wolf_contracts.engine import Spend, Tokens


def by_project(spends: list[Spend], root: Path, owner: Callable[[str], str]) -> list[TokenSpend]:
    """Each directory counts for the project it is in: a worktree inside one is part of it. What
    nobody is noted for was spent by whoever owns the project."""
    inside = {cwd: Path(cwd).relative_to(root).parts for cwd in {spend.cwd for spend in spends}}
    return merged(
        TokenSpend(
            hour=spend.hour,
            project=parts[0],
            model=spend.model,
            replies=spend.replies,
            tokens=spend.tokens,
            person=spend.person or owner(parts[0]),
        )
        for spend in spends
        if (parts := inside[spend.cwd])
    )


def merged(spends: Iterable[TokenSpend]) -> list[TokenSpend]:
    """One row for each hour, project, model and person."""
    total: dict[tuple[int, str, str, str], list[int]] = {}
    for spend in spends:
        tokens = spend.tokens
        held = total.setdefault((spend.hour, spend.project, spend.model, spend.person), [0] * 5)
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
            person=person,
        )
        for (hour, project, model, person), (replies, fresh, output, read, written) in sorted(
            total.items()
        )
    ]
