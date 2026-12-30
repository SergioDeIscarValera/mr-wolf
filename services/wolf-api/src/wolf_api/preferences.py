"""What the administrator sets while the service runs, over what its environment set."""

import logging
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

from pydantic import ValidationError

from wolf_api.errors import ApiError
from wolf_api.files import write_whole
from wolf_api.settings import COAUTHOR, Settings
from wolf_contracts.api import SettingsChange, WindowLimit

log = logging.getLogger(__name__)
# Those that mean the same in both, whatever they hold.
ALIKE = (
    "hears",
    "speaks",
    "effort",
    "calls",
    "call_model",
    "call_effort",
    "permissions",
    "terminal",
    "idle_seconds",
)


def _over(base: Settings, held: SettingsChange) -> Settings:
    """What no longer fits the environment, such as a browser it stopped naming, is left out."""
    limits, head_starts = dict(base.limits), dict(base.head_starts)
    for name, window in (held.limits or {}).items():
        if name in base.limits:
            limits[name] = window.limit
            head_starts.pop(name, None)
            if window.head_start is not None:
                head_starts[name] = window.head_start
    levels = {level.name: level for level in held.levels or ()}
    alike = {name: said for name in ALIKE if (said := getattr(held, name)) is not None}
    return replace(
        base,
        limits=limits,
        head_starts=head_starts,
        model=base.model if held.model is None else held.model or None,
        levels=tuple(levels.get(level.name, level) for level in base.levels),
        coauthor=base.coauthor if held.coauthor is None else COAUTHOR if held.coauthor else None,
        browser=held.browser
        if held.browser and held.browser in (base.browsers or {})
        else base.browser,
        **alike,
    )


def windows(settings: Settings) -> Mapping[str, WindowLimit]:
    return {
        name: WindowLimit(limit=limit, head_start=settings.head_starts.get(name))
        for name, limit in settings.limits.items()
    }


class Preferences:
    """In memory, and in one file when given a path."""

    def __init__(self, base: Settings, path: Path | None = None) -> None:
        self._base, self._path = base, path
        self._held = self._load()
        self.current = _over(base, self._held)

    @property
    def changed(self) -> bool:
        return self._held != SettingsChange()

    def change(self, change: SettingsChange) -> None:
        if unknown := set(change.limits or {}) - set(self._base.limits):
            raise ApiError(422, "unknown_window", f"No limit is set on {', '.join(unknown)}.")
        if change.browser is not None and change.browser not in (self._base.browsers or {}):
            raise ApiError(422, "unknown_browser", f"No browser {change.browser}.")
        said = {name: value for name, value in change if value is not None}
        limits = (self._held.limits or {}) | (change.limits or {})
        self._hold(self._held.model_copy(update=said | {"limits": limits or None}))

    def reset(self) -> None:
        self._hold(SettingsChange())

    def _hold(self, held: SettingsChange) -> None:
        if self._path is not None:
            write_whole(self._path, held.model_dump_json(exclude_none=True))
        self._held, self.current = held, _over(self._base, held)

    def _load(self) -> SettingsChange:
        if self._path is None or not self._path.exists():
            return SettingsChange()
        try:
            return SettingsChange.model_validate_json(self._path.read_bytes())
        except ValidationError:
            log.exception("%s cannot be read: the environment stands alone", self._path)
            return SettingsChange()
