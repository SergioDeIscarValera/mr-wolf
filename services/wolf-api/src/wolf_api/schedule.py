"""When a job is due: five cron fields in the time of the machine, or one moment.

Written here and not taken from a library: it is the whole of what a job needs, a page of it.
Times are those of the clock on the wall. An hour the clock skips or repeats when it changes
is not treated apart.
"""

from datetime import datetime, timedelta

# What each cron field may hold, in order: minute, hour, day of month, month, day of week.
RANGES = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))
# A job is looked for this far ahead: a 29th of February is at most eight years away.
HORIZON = 366 * 8


def _field(text: str, low: int, high: int) -> set[int]:
    """The values one field allows: `*`, `5`, `1-5`, `*/15`, `8-18/2`, or several by commas."""
    values: set[int] = set()
    for part in text.split(","):
        span, _, step = part.partition("/")
        first, _, last = (f"{low}-{high}" if span == "*" else span).partition("-")
        start, end = int(first), int(last or (high if step else first))
        if not (low <= start <= end <= high) or int(step or 1) < 1:
            raise ValueError(part)
        values.update(range(start, end + 1, int(step or 1)))
    return values


def _cron(text: str) -> tuple[set[int], set[int], set[int], set[int], set[int], bool]:
    fields = text.split()
    if len(fields) != len(RANGES):
        raise ValueError(text)
    minutes, hours, days, months, weekdays = (
        _field(field, low, high) for field, (low, high) in zip(fields, RANGES, strict=True)
    )
    # Sunday is 0 or 7. Here it is 0 and Monday 1, as cron counts.
    weekdays = {day % 7 for day in weekdays}
    # As cron does: with both days restricted, either one makes a day due.
    either = fields[2] != "*" and fields[4] != "*"
    return minutes, hours, days, months, weekdays, either


def next_after(schedule: str, after: datetime) -> datetime | None:
    """The first moment past `after` the schedule is due, or None when it never is again.

    Raises ValueError for a schedule that is neither five cron fields nor a moment.
    """
    try:
        once = datetime.fromisoformat(schedule)
    except ValueError:
        once = None
    if once is not None:
        # A moment said with its offset is that moment, on the clock of this machine.
        local = once.astimezone().replace(tzinfo=None) if once.tzinfo else once
        return local if local > after else None
    try:
        minutes, hours, days, months, weekdays, either = _cron(schedule)
    except ValueError:
        raise ValueError(
            f"`{schedule}` is not a schedule: five cron fields, or a moment like 2026-12-01T09:00."
        ) from None
    start = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    for ahead in range(HORIZON):
        day = start.date() + timedelta(days=ahead)
        on_day, on_weekday = day.day in days, day.isoweekday() % 7 in weekdays
        if day.month not in months or not (
            on_day or on_weekday if either else on_day and on_weekday
        ):
            continue
        for hour in sorted(hours):
            for minute in sorted(minutes):
                moment = datetime(day.year, day.month, day.day, hour, minute)
                if moment >= start:
                    return moment
    return None
