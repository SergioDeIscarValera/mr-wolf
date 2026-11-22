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
