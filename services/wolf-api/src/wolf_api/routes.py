"""The HTTP routes. Each one answers in the models of `wolf_contracts.api`."""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Request, Response

from wolf_api import auth
from wolf_api.context import Wolf, logged_in, require_login
from wolf_api.errors import ApiError
from wolf_api.sessions import LiveSession, spec_for
from wolf_api.sessions import projects as projects_of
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
USAGE_FRESH_WORKING, USAGE_FRESH_IDLE = 60, 300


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


@router.get("/projects")
async def projects(wolf: Wolf) -> list[Project]:
    return [Project(name=name) for name in projects_of(wolf.settings)]


@router.post("/sessions", status_code=201)
async def open_session(request: SessionRequest, wolf: Wolf) -> SessionInfo:
    session = LiveSession(request.project, spec_for(wolf.settings, request), wolf.engine.open)
    await session.connect()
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
    # Every open page asks, every half minute, and a measurement starts a process. While
    # turns run they report their own usage; with none running, the account barely moves.
    working = any(session.state == "busy" for session in wolf.registry.all())
    await wolf.engine.measure(fresh=USAGE_FRESH_WORKING if working else USAGE_FRESH_IDLE)
    guard = wolf.engine.guard
    return UsageStatus(usage=guard.last, limits=dict(guard.limits))


@router.get("/options")
async def options(wolf: Wolf) -> Options:
    return Options(
        models=await wolf.engine.models(),
        model=wolf.settings.model,
        effort=wolf.settings.effort,
    )
