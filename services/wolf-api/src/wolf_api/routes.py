"""The HTTP routes. Each one answers in the models of `wolf_contracts.api`."""

from pathlib import Path

from fastapi import APIRouter

from wolf_api.context import Wolf
from wolf_api.settings import Settings
from wolf_contracts.api import Project

router = APIRouter()


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


def _projects(settings: Settings) -> dict[str, Path]:
    """The directories right under the root: nothing else can be named."""
    children = sorted(settings.projects_root.iterdir())
    return {path.name: path for path in children if path.is_dir() and path.name[0] != "."}


@router.get("/projects")
async def projects(wolf: Wolf) -> list[Project]:
    return [Project(name=name) for name in _projects(wolf.settings)]
