"""What a deployment sets, read from its environment."""

import os
import shlex
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import get_args

from wolf_agent.usage import HEAD_STARTS, LIMITS
from wolf_api.auth import cookie_of
from wolf_contracts.api import Level
from wolf_contracts.engine import Effort, Permissions

# What lets anybody in: the API keeps them, and no process it starts inherits them.
SECRETS = ("WOLF_PASSWORD_HASH", "WOLF_SECRET")
# The bot of the Mr. Wolf GitHub App: GitHub shows its logo beside the person on a commit.
COAUTHOR = "Mr. Wolf <365276186+mr-wolf-agent[bot]@users.noreply.github.com>"

# How much thinking a session gets, for whoever would rather not pick a model and an effort.
LEVELS = (
    Level(name="Low", model="haiku", effort="medium"),
    Level(name="Medium", model="sonnet", effort="high"),
    Level(name="High", model="opus", effort="high"),
)


@dataclass(frozen=True)
class Settings:
    projects_root: Path
    # What `./wolf` calls the deployment, for a machine that runs more than one.
    name: str = "wolf"
    limits: Mapping[str, float] = field(default_factory=lambda: LIMITS)
    usage_check_seconds: float = 300
    # The windows whose limit is earned as they go by, and the part there is from the start.
    head_starts: Mapping[str, float] = field(default_factory=lambda: HEAD_STARTS)
    model: str | None = None
    effort: Effort = "medium"
    levels: tuple[Level, ...] = LEVELS
    calls: bool = True
    # Whoever answers a call must be quick: what takes thought is done by the sessions he starts.
    call_model: str = "haiku"
    call_effort: Effort = "low"
    permissions: Permissions = "auto"
    web_dist: Path | None = None
    data_dir: Path | None = None
    # How long a session sits untouched before its engine process is let go.
    idle_seconds: float = 60
    # The tool servers of the user that start with every session instead of when one calls them.
    eager_servers: frozenset[str] = frozenset()
    # Browsers a session may drive, by the name a person calls each: empty, none at all.
    browsers: Mapping[str, str] | None = None
    # The one a session gets when it asks for none by name. Unset: the first of them.
    browser: str = ""
    # How the browser of this machine is started, for the API to open, show and close it.
    browser_command: tuple[str, ...] = ()
    # The profile it runs on. Unset: one of its own, empty, under the data directory.
    browser_profile: Path | None = None
    password_hash: str | None = None
    secret: str | None = None
    # Whether each session has a terminal of this machine for the person to type in.
    terminal: bool = True
    # Whether what the person says is turned into text, and what the agent writes into sound, each
    # by a model on this machine.
    hears: bool = False
    speaks: bool = False
    # Who signs every commit of a session beside the person. None: nobody.
    coauthor: str | None = COAUTHOR

    def __post_init__(self) -> None:
        if self.browser and self.browser not in (self.browsers or {}):
            raise ValueError(f"WOLF_BROWSER is {self.browser}, which WOLF_BROWSERS does not name")
        if bool(self.password_hash) != bool(self.secret):
            raise ValueError("WOLF_PASSWORD_HASH and WOLF_SECRET go together: set both or neither")

    @property
    def default_browser(self) -> str:
        return self.browser or next(iter(self.browsers or {}), "")

    @property
    def cookie(self) -> str:
        return cookie_of(self.name)

    @property
    def takes_calls(self) -> bool:
        return self.calls and self.hears and self.speaks

    @property
    def login(self) -> bool:
        return bool(self.password_hash)

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> Settings:
        limits = env.get("WOLF_LIMITS")
        voice = _switch("WOLF_VOICE", env.get("WOLF_VOICE") or "off")
        return cls(
            projects_root=Path(env["WOLF_PROJECTS_ROOT"]).expanduser().resolve(),
            name=env.get("WOLF_NAME") or "wolf",
            limits=_shares(limits) if limits else LIMITS,
            head_starts=_head_starts(env["WOLF_PACED"]) if "WOLF_PACED" in env else HEAD_STARTS,
            usage_check_seconds=float(env.get("WOLF_USAGE_CHECK_SECONDS", 300)),
            model=env.get("WOLF_MODEL") or None,
            effort=_effort(env.get("WOLF_EFFORT", "medium")),
            permissions=_permissions(env.get("WOLF_PERMISSIONS") or "auto"),
            idle_seconds=float(env.get("WOLF_IDLE_SECONDS") or 60),
            eager_servers=_names(env.get("WOLF_EAGER_SERVERS", "")),
            browsers=_named(env.get("WOLF_BROWSERS", "")),
            browser=env.get("WOLF_BROWSER", "").strip(),
            browser_command=tuple(shlex.split(env.get("WOLF_BROWSER_COMMAND", ""))),
            # Not resolved: a browser may know its profile by a link that moves with its version.
            browser_profile=Path(profile).expanduser()
            if (profile := env.get("WOLF_BROWSER_PROFILE"))
            else None,
            password_hash=env.get("WOLF_PASSWORD_HASH") or None,
            secret=env.get("WOLF_SECRET") or None,
            terminal=_switch("WOLF_TERMINAL", env.get("WOLF_TERMINAL") or "on"),
            hears=voice,
            speaks=voice,
            coauthor=COAUTHOR
            if _switch("WOLF_COAUTHOR", env.get("WOLF_COAUTHOR") or "on")
            else None,
            data_dir=Path(data).expanduser().resolve()
            if (data := env.get("WOLF_DATA_DIR"))
            else None,
            web_dist=Path(dist).expanduser().resolve()
            if (dist := env.get("WOLF_WEB_DIST"))
            else None,
        )


def _names(text: str) -> frozenset[str]:
    """`seven_day,five_hour`, or nothing for none."""
    return frozenset(name.strip() for name in text.split(",") if name.strip())


def _head_starts(text: str) -> dict[str, float]:
    """`seven_day,five_hour`, each with the head start a week has unless told otherwise."""
    return dict.fromkeys(_names(text), HEAD_STARTS["seven_day"])


def _shares(text: str) -> dict[str, float]:
    """`five_hour=0.8,seven_day=0.5` as a share of each window, from 0 to 1."""
    shares = {
        name.strip(): float(share) for name, share in (pair.split("=") for pair in text.split(","))
    }
    if not all(0 < share <= 1 for share in shares.values()):
        raise ValueError(f"WOLF_LIMITS holds a share outside 0 to 1: {text}")
    return shares


def _named(text: str) -> dict[str, str] | None:
    """`server=<device id>,laptop=<device id>`. `on` alone: any browser, none of them named."""
    if text.strip() in ("", "off"):
        return None
    if text.strip() == "on":
        return {}
    pairs = (pair.split("=") for pair in text.split(","))
    return {name.strip(): device.strip() for name, device in pairs}


def _switch(name: str, text: str) -> bool:
    if text not in ("on", "off"):
        raise ValueError(f"{name} is {text!r}, not one of: on, off")
    return text == "on"


def _permissions(text: str) -> Permissions:
    if text == "ask":
        return "ask"
    if text == "auto":
        return "auto"
    raise ValueError(f"WOLF_PERMISSIONS is {text!r}, not one of: ask, auto")


def _effort(text: str) -> Effort:
    levels: tuple[Effort, ...] = get_args(Effort.__value__)
    for level in levels:
        if level == text:
            return level
    raise ValueError(f"WOLF_EFFORT is {text!r}, not one of: {', '.join(levels)}")
