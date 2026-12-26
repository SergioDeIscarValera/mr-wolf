"""The analytics as somebody who does not reach every project may read them."""

from wolf_api.analytics.tokens import merged
from wolf_contracts.api import Analytics

# What stands for the projects a reader does not reach.
ELSEWHERE = ""


def within(analytics: bytes, reached: frozenset[str]) -> bytes:
    """Only what was done in the projects `reached`, and yet all that everybody spent: the
    allowance is one for all, and who spends it is everybody's business."""
    whole = Analytics.model_validate_json(analytics)
    cut = {
        table: [row for row in getattr(whole, table) if row.project in reached]
        for table in ("sessions", "turns", "tools", "files", "commits", "pulls")
    }
    tokens = merged(
        spend if spend.project in reached else spend.model_copy(update={"project": ELSEWHERE})
        for spend in whole.tokens
    )
    return whole.model_copy(update=cut | {"tokens": tokens}).model_dump_json().encode()
