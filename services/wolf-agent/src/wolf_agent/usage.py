"""How much of the account a deployment lets the agents spend."""

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from wolf_contracts.engine import UsageReported

LIMITS: Mapping[str, float] = {"five_hour": 0.8, "seven_day": 0.5}


@dataclass
class UsageGuard:
    limits: Mapping[str, float] = field(default_factory=lambda: LIMITS)
    max_age: float = 900
    clock: Callable[[], float] = time.time
    last: UsageReported | None = None
    _read_at: float | None = None

    def record(self, usage: UsageReported) -> None:
        self.last, self._read_at = usage, self.clock()

    def read_within(self, seconds: float) -> bool:
        """Whether the last reading is that recent: measuring starts a process, so not twice."""
        return self._read_at is not None and self.clock() - self._read_at <= seconds

    @property
    def stale(self) -> bool:
        return self._read_at is None or self.clock() - self._read_at > self.max_age

    def refusal(self) -> str | None:
        """Why no turn may run now. An unknown usage refuses like a spent one."""
        if self.last is None or self.stale:
            return "The usage of the account is unknown."
        for name, limit in self.limits.items():
            window = self.last.windows.get(name)
            if window is None:
                return f"The usage of the {name} window is unknown."
            if window.used >= limit:
                return f"The {name} window is at {window.used:.0%} and its limit is {limit:.0%}."
        return None
