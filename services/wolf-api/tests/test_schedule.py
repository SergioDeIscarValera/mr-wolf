from datetime import datetime

import pytest

from wolf_api.schedule import next_after

# A Tuesday.
NOW = datetime(2026, 12, 1, 9, 30, 15)


@pytest.mark.parametrize(
    ("schedule", "due"),
    [
        ("* * * * *", datetime(2026, 12, 1, 9, 31)),
        ("30 9 * * *", datetime(2026, 12, 2, 9, 30)),
        ("0 9 * * 1-5", datetime(2026, 12, 2, 9, 0)),
        ("*/15 * * * *", datetime(2026, 12, 1, 9, 45)),
        ("0 8-18/5 * * *", datetime(2026, 12, 1, 13, 0)),
        ("0 0 1 1 *", datetime(2027, 1, 1, 0, 0)),
        ("0 12 * * 0", datetime(2026, 12, 6, 12, 0)),
        ("0 12 * * 7", datetime(2026, 12, 6, 12, 0)),
        ("0 0 29 2 *", datetime(2028, 2, 29, 0, 0)),
        # Both days restricted: the 15th, or any Friday, whichever comes first.
        ("0 0 15 * 5", datetime(2026, 12, 4, 0, 0)),
        ("0,45 10 * * *", datetime(2026, 12, 1, 10, 0)),
    ],
)
def test_a_cron_schedule_is_due_at_the_first_moment_that_fits_every_field(
    schedule: str, due: datetime
) -> None:
    assert next_after(schedule, NOW) == due


def test_a_moment_is_due_once_and_never_after_it() -> None:
    assert next_after("2026-12-01T10:00", NOW) == datetime(2026, 12, 1, 10, 0)
    assert next_after("2026-12-01T09:30", NOW) is None
    zoned = datetime.fromisoformat("2026-12-01T10:00:00+05:00")
    assert next_after(zoned.isoformat(), datetime(2026, 1, 1)) == zoned.astimezone().replace(
        tzinfo=None
    )


@pytest.mark.parametrize(
    "schedule",
    ["", "every day", "* * * *", "60 * * * *", "* 24 * * *", "5-1 * * * *", "*/0 * * * *"],
)
def test_what_is_not_a_schedule_is_refused_with_what_one_looks_like(schedule: str) -> None:
    with pytest.raises(ValueError, match="five cron fields"):
        next_after(schedule, NOW)


def test_a_date_that_never_comes_is_never_due() -> None:
    assert next_after("0 0 31 2 *", NOW) is None
