"""How much of the account a deployment lets the agents spend."""

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from wolf_contracts.engine import UsageReported, Window

LIMITS: Mapping[str, float] = {"five_hour": 0.8, "seven_day": 0.5}
# How long each window of the account lasts, in seconds.
LENGTHS: Mapping[str, float] = {"five_hour": 5 * 3600, "seven_day": 7 * 86400}
# The windows whose limit is earned as they go by, instead of standing whole from the start, and
# the part of it that is there from their first moment: one day of a week.
HEAD_STARTS: Mapping[str, float] = {"seven_day": 1 / 7}


@dataclass
class UsageGuard:
    limits: Mapping[str, float] = field(default_factory=lambda: LIMITS)
    max_age: float = 900
    clock: Callable[[], float] = time.time
    last: UsageReported | None = None
    head_starts: Mapping[str, float] = field(default_factory=lambda: HEAD_STARTS)
    _read_at: float | None = None

    def record(self, usage: UsageReported) -> None:
        now = self.clock()
        # The account leaves out a window that has just reset, until something is spent in the next.
        reset = {
            name: Window(used=0, resets_at=window.resets_at)
            for name, window in (self.last.windows if self.last else {}).items()
            if window.resets_at is not None and 0 <= now - window.resets_at <= self.max_age
        }
        self.last, self._read_at = UsageReported(windows=reset | usage.windows), now

    def read_within(self, seconds: float) -> bool:
        """Whether the last reading is that recent: measuring starts a process, so not twice."""
        return self._read_at is not None and self.clock() - self._read_at <= seconds

    @property
    def stale(self) -> bool:
        return self._read_at is None or self.clock() - self._read_at > self.max_age

    def _gone(self, name: str) -> float | None:
        """How much of a paced window has gone by, from 0 to 1. None when it is not paced."""
        window = self.last.windows.get(name) if self.last else None
        if name not in self.head_starts or name not in LENGTHS or window is None:
            return None
        if window.resets_at is None:
            return None
        return min(1.0, max(0.0, 1 - (window.resets_at - self.clock()) / LENGTHS[name]))

    def allowed(self, name: str) -> float:
        """The share of the window that may be spent by now.

        A paced window opens with its head start and earns the rest evenly, reaching its
        limit as it resets: a week cannot be spent on its first day.
        """
        gone = self._gone(name)
        if gone is None:
            return self.limits[name]
        return self.limits[name] * min(1.0, gone + self.head_starts[name])

    def _opens_in(self, name: str, used: float) -> float | None:
        """Seconds until a paced window allows what is already spent. None when it never will."""
        gone = self._gone(name)
        if gone is None:
            return None
        needed = used / self.limits[name] - self.head_starts[name]
        if needed >= 1:
            return None
        return max(0.0, needed - gone) * LENGTHS[name]

    def refusal(self) -> str | None:
        """Why no turn may run now. An unknown usage refuses like a spent one."""
        if self.last is None or self.stale:
            return "The usage of the account is unknown."
        for name, limit in self.limits.items():
            window = self.last.windows.get(name)
            if window is None:
                return f"The usage of the {name} window is unknown."
            allowed = self.allowed(name)
            if window.used < allowed:
                continue
            if allowed >= limit:
                return f"The {name} window is at {window.used:.0%} and its limit is {limit:.0%}."
            wait = self._opens_in(name, window.used)
            opens = f" It opens again in about {_span(wait)}." if wait is not None else ""
            return (
                f"The {name} window is at {window.used:.0%} and may be at {allowed:.0%} by now; "
                f"its limit rises to {limit:.0%} by the reset.{opens}"
            )
        return None


def _span(seconds: float) -> str:
    hours = seconds / 3600
    if hours < 1:
        return f"{max(1, round(seconds / 60))} min"
    return f"{round(hours)} h" if hours < 48 else f"{round(hours / 24)} days"
