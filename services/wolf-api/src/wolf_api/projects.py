"""The projects of a deployment: the directories right under its root, made, renamed and binned."""

from datetime import datetime
from pathlib import Path

from wolf_api.errors import ApiError
from wolf_api.registry import SessionRegistry
from wolf_api.sessions import projects
from wolf_api.settings import Settings

# Where a deleted project goes. Hidden, so it is never listed as a project.
BIN = ".trash"


def _existing(settings: Settings, name: str) -> Path:
    directory = projects(settings).get(name)
    if directory is None:
        raise ApiError(404, "project_not_found", f"No project {name}.")
    return directory


def _free(settings: Settings, name: str) -> Path:
    target = settings.projects_root / name
    if target.exists():
        raise ApiError(409, "project_exists", f"There is already something called {name}.")
    return target


def _unused(registry: SessionRegistry, name: str) -> None:
    """A session works inside its project: neither moves while one is open."""
    if any(session.project == name for session in registry.all()):
        raise ApiError(409, "project_in_use", f"Close the sessions of {name} first.")


def create(settings: Settings, name: str) -> None:
    _free(settings, name).mkdir()


def rename(settings: Settings, registry: SessionRegistry, name: str, new: str) -> None:
    directory = _existing(settings, name)
    _unused(registry, name)
    directory.rename(_free(settings, new))


def discard(settings: Settings, registry: SessionRegistry, name: str) -> Path:
    """Moves the project out of sight instead of deleting it: a click must not destroy work."""
    directory = _existing(settings, name)
    _unused(registry, name)
    bin_ = settings.projects_root / BIN
    bin_.mkdir(exist_ok=True)
    target = bin_ / f"{name}.{datetime.now():%Y%m%d-%H%M%S}"
    directory.rename(target)
    return target
