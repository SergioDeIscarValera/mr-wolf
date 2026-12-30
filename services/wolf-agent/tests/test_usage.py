from wolf_agent.usage import UsageGuard
from wolf_contracts.engine import UsageReported, Window


def usage(five_hour: float, seven_day: float = 0.1) -> UsageReported:
    return UsageReported(
        windows={
            "five_hour": Window(used=five_hour, resets_at=0),
            "seven_day": Window(used=seven_day, resets_at=0),
        }
    )


def test_usage_under_every_limit_lets_turns_run() -> None:
    guard = UsageGuard()
    guard.record(usage(five_hour=0.79, seven_day=0.49))
    assert guard.refusal() is None


def test_a_window_at_its_limit_refuses_and_says_which() -> None:
    guard = UsageGuard(limits={"five_hour": 0.8, "seven_day": 0.5})
    guard.record(usage(five_hour=0.2, seven_day=0.5))
    assert guard.refusal() == "The seven_day window is at 50% and its limit is 50%."


def test_unknown_usage_refuses() -> None:
    now = [0.0]
    guard = UsageGuard(max_age=60, clock=lambda: now[0])
    assert guard.refusal() == "The usage of the account is unknown."
    guard.record(UsageReported(windows={}))
    assert guard.refusal() == "The usage of the five_hour window is unknown."
    guard.record(usage(five_hour=0.1))
    now[0] = 61
    assert guard.refusal() == "The usage of the account is unknown."


def test_a_window_left_out_as_it_resets_is_empty_and_not_unknown() -> None:
    now = [0.0]
    guard = UsageGuard(limits={"five_hour": 0.8}, max_age=60, clock=lambda: now[0])
    without = UsageReported(windows={})
    guard.record(UsageReported(windows={"five_hour": Window(used=0.8, resets_at=100)}))
    # Left out before its time, nothing says how much of it is spent.
    now[0] = 99
    held = guard.last
    guard.record(without)
    assert guard.refusal() == "The usage of the five_hour window is unknown."

    guard.last = held
    for now[0] in (105, 135, 160):
        guard.record(without)
        assert guard.refusal() is None, now[0]
    # Left out for longer than a reading is good for, it is unknown again.
    now[0] = 165
    guard.record(without)
    assert guard.refusal() == "The usage of the five_hour window is unknown."


WEEK, DAY = 7 * 86400, 86400


def paced(day: float, used: float) -> UsageGuard:
    """A guard `day` days into a week limited to 80%, with `used` of it spent."""
    guard = UsageGuard(limits={"seven_day": 0.8}, clock=lambda: day * DAY)
    guard.record(UsageReported(windows={"seven_day": Window(used=used, resets_at=WEEK)}))
    return guard


def test_a_week_is_earned_day_by_day_and_whole_only_at_its_end() -> None:
    # One day is there from the start; each day that goes by adds another seventh.
    for day, allowed in ((0, 0.8 / 7), (1, 1.6 / 7), (3, 3.2 / 7), (6, 0.8), (7, 0.8)):
        assert abs(paced(day, 0).allowed("seven_day") - allowed) < 1e-9, day
    assert paced(3, 0.45).refusal() is None
    assert paced(6.5, 0.79).refusal() is None


def test_a_week_spent_ahead_of_its_days_waits_and_says_until_when() -> None:
    ahead = paced(1, 0.4)
    assert ahead.refusal() == (
        "The seven_day window is at 40% and may be at 23% by now; "
        "its limit rises to 80% by the reset. It opens again in about 36 h."
    )
    assert paced(2.6, 0.4).refusal() is None
    # Past the whole limit it is the plain refusal: no day of this week will open it.
    assert paced(6.9, 0.8).refusal() == "The seven_day window is at 80% and its limit is 80%."


def test_only_the_windows_named_are_paced() -> None:
    plain = UsageGuard(limits={"seven_day": 0.8}, head_starts={}, clock=lambda: 0.0)
    plain.record(UsageReported(windows={"seven_day": Window(used=0.7, resets_at=WEEK)}))
    assert (plain.allowed("seven_day"), plain.refusal()) == (0.8, None)
    # A window that does not say when it resets cannot be paced: its whole limit stands.
    unknown = UsageGuard(limits={"seven_day": 0.8}, clock=lambda: 0.0)
    unknown.record(UsageReported(windows={"seven_day": Window(used=0.7)}))
    assert unknown.refusal() is None


def test_each_window_is_earned_from_a_head_start_of_its_own() -> None:
    halfway = {"five_hour": Window(used=0, resets_at=2.5 * 3600)}
    guard = UsageGuard(limits={"five_hour": 0.8}, head_starts={"five_hour": 0.2}, clock=lambda: 0.0)
    guard.record(UsageReported(windows=halfway))
    assert abs(guard.allowed("five_hour") - 0.8 * 0.7) < 1e-9
    # Set while the service runs, it holds from the next question.
    guard.head_starts = {"five_hour": 0.4}
    assert abs(guard.allowed("five_hour") - 0.8 * 0.9) < 1e-9
