"""The HTTP routes. Each one answers in the models of `wolf_contracts.api`."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Request, Response

from wolf_agent.engine import SessionSpec
from wolf_agent.persona import WOLFE
from wolf_api import auth
from wolf_api.context import Wolf, logged_in, require_login
from wolf_api.errors import ApiError
from wolf_api.sessions import LiveSession
from wolf_api.settings import Settings
from wolf_contracts.api import (
    Access,
    Login,
    Options,
    Project,
    SessionInfo,
    SessionRequest,
    UsageStatus,
)
from wolf_contracts.engine import Command

# What anybody may call: is it up, does it ask for a login, and the login itself.
door = APIRouter()
router = APIRouter(dependencies=[Depends(require_login)])


@door.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@door.get("/access")
async def access(request: Request, wolf: Wolf) -> Access:
    return Access(login=wolf.settings.login, authenticated=logged_in(request, wolf))


@door.post("/login")
async def login(attempt: Login, request: Request, response: Response, wolf: Wolf) -> Access:
    stored, secret = wolf.settings.password_hash, wolf.settings.secret
    if stored is None or secret is None:
        return Access(login=False, authenticated=True)
    if wolf.attempts.locked():
        raise ApiError(429, "too_many_attempts", "Too many wrong passwords. Wait a minute.")
    if not auth.verify_password(attempt.password, stored):
        wolf.attempts.failed()
        raise ApiError(401, "wrong_password", "That is not the password.")
    response.set_cookie(
        auth.COOKIE,
        auth.issue(secret),
        max_age=auth.LIFETIME,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )
    return Access(login=True, authenticated=True)


@door.post("/logout", status_code=204)
async def logout(response: Response) -> None:
    response.delete_cookie(auth.COOKIE, httponly=True, samesite="strict")


def _projects(settings: Settings) -> dict[str, Path]:
    """The directories right under the root: nothing else can be named."""
    children = sorted(settings.projects_root.iterdir())
    return {path.name: path for path in children if path.is_dir() and path.name[0] != "."}


@router.get("/projects")
async def projects(wolf: Wolf) -> list[Project]:
    return [Project(name=name) for name in _projects(wolf.settings)]


@router.post("/sessions", status_code=201)
async def open_session(request: SessionRequest, wolf: Wolf) -> SessionInfo:
    directory = _projects(wolf.settings).get(request.project)
    if directory is None:
        raise ApiError(404, "project_not_found", f"No project {request.project}.")
    spec = SessionSpec(
        cwd=directory,
        resume=request.resume,
        instructions=WOLFE,
        model=request.model or wolf.settings.model,
        effort=request.effort or wolf.settings.effort,
    )
    session = LiveSession(request.project, spec, await wolf.engine.open(spec))
    wolf.registry.add(session)
    return session.info


@router.get("/sessions")
async def sessions(wolf: Wolf) -> list[SessionInfo]:
    return [session.info for session in wolf.registry.all()]


@router.get("/sessions/{session_id}")
async def session(session_id: str, wolf: Wolf) -> SessionInfo:
    return wolf.registry.get(session_id).info


@router.delete("/sessions/{session_id}", status_code=204)
async def close_session(session_id: str, wolf: Wolf) -> None:
    await wolf.registry.remove(session_id).close()


@router.post("/sessions/{session_id}/commands", status_code=202)
async def command(session_id: str, command: Annotated[Command, Body()], wolf: Wolf) -> None:
    await wolf.registry.get(session_id).send(command)


@router.get("/usage")
async def usage(wolf: Wolf) -> UsageStatus:
    await wolf.engine.measure()
    guard = wolf.engine.guard
    return UsageStatus(usage=guard.last, limits=dict(guard.limits))


@router.get("/options")
async def options(wolf: Wolf) -> Options:
    return Options(
        models=await wolf.engine.models(),
        model=wolf.settings.model,
        effort=wolf.settings.effort,
    )
