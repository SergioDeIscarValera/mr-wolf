"""The HTTP routes. Each one answers in the models of `wolf_contracts.api`."""

import gzip
import logging
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Header, Request, Response
from fastapi.responses import FileResponse

from wolf_api import auth, closing, leftovers
from wolf_api import projects as shelf
from wolf_api.context import (
    Context,
    Me,
    Reached,
    Wolf,
    caller,
    require_login,
    require_owner,
    require_project,
    session_for,
    token_of,
)
from wolf_api.errors import ApiError
from wolf_api.sessions import LiveSession, spec_for
from wolf_api.sessions import projects as projects_of
from wolf_contracts.api import (
    Access,
    Analytics,
    Frame,
    JobChange,
    Level,
    Login,
    Options,
    Project,
    ProjectChange,
    ProjectRequest,
    RewindRequest,
    SessionChange,
    SessionInfo,
    SessionRequest,
    UsageStatus,
    VersionRequest,
)
from wolf_contracts.engine import ADMIN, Command, Job, Media, Prompt

# What anybody may call: is it up, does it ask for a login, and the login itself.
door = APIRouter()
router = APIRouter(dependencies=[Depends(require_login)])
log = logging.getLogger(__name__)
# Which of the devices that take notices is asking, by the name it gave itself.
type From = Annotated[str, Header(alias="x-wolf-device")]
USAGE_FRESH_WORKING, USAGE_FRESH_IDLE = 60, 300
# How much thinking a job gets, for whoever would rather not pick a model and an effort.
LEVELS = (
    Level(name="Low", model="haiku", effort="medium"),
    Level(name="Medium", model="sonnet", effort="high"),
    Level(name="High", model="opus", effort="high"),
)


@door.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


def access_of(wolf: Context, person: str | None) -> Access:
    """What a caller is told of the door, and of themselves once through it."""
    login = wolf.settings.login
    return Access(
        login=login,
        authenticated=person is not None,
        shared=login and wolf.people.shared,
        person=wolf.people.get(person) if login and person else None,
    )


def let_in(wolf: Context, person: str, request: Request, response: Response) -> Access:
    """Logs the browser that asks in as that person."""
    response.set_cookie(
        wolf.settings.cookie,
        wolf.logins.open(person, request.headers.get("user-agent", "")),
        max_age=auth.LIFETIME,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )
    return access_of(wolf, person)


@door.get("/access")
async def access(request: Request, wolf: Wolf) -> Access:
    return access_of(wolf, caller(request, wolf))


@door.post("/login")
async def login(attempt: Login, request: Request, response: Response, wolf: Wolf) -> Access:
    if not wolf.settings.login:
        return access_of(wolf, ADMIN)
    # With no address it is the administrator. The ones nobody has count together.
    email = attempt.email.strip()
    known = wolf.people.find(email) if email else wolf.people.get(ADMIN)
    tried = wolf.door.of(known.id if known else "")
    if tried.locked():
        raise ApiError(429, "too_many_attempts", "Too many wrong passwords. Wait a minute.")
    person = wolf.people.check(email, attempt.password)
    if person is None:
        tried.failed()
        raise ApiError(401, "wrong_password", "That is not the password.")
    return let_in(wolf, person, request, response)


@door.post("/logout", status_code=204)
async def logout(request: Request, response: Response, wolf: Wolf) -> None:
    await wolf.logins.leave(token_of(request))
    response.delete_cookie(wolf.settings.cookie, httponly=True, samesite="strict")


def project_of(wolf: Context, name: str) -> Project:
    return Project(
        name=name,
        archived=name in wolf.archive,
        owner=wolf.sharing.owner(name),
        members=wolf.sharing.members(name),
    )


@router.get("/projects")
async def projects(me: Me, wolf: Wolf) -> list[Project]:
    names = projects_of(wolf.settings)
    return [project_of(wolf, name) for name in names if wolf.sharing.reaches(me, name)]


@router.post("/projects", status_code=201)
async def create_project(request: ProjectRequest, me: Me, wolf: Wolf) -> Project:
    shelf.create(wolf.settings, request.name)
    wolf.sharing.take(request.name, me)
    wolf.changes.tell("projects")
    return project_of(wolf, request.name)


@router.patch("/projects/{name}")
async def change_project(name: str, change: ProjectChange, me: Me, wolf: Wolf) -> Project:
    require_owner(wolf, me, name)
    if change.name is not None:
        shelf.rename(wolf.settings, wolf.registry, wolf.jobs, wolf.archive, name, change.name)
        wolf.sharing.moved(name, change.name)
        name = change.name
    if change.archived is not None:
        shelf.mark(wolf.settings, wolf.registry, wolf.archive, name, change.archived)
    wolf.changes.tell("projects")
    return project_of(wolf, name)


@router.delete("/projects/{name}", status_code=204)
async def discard_project(name: str, me: Me, wolf: Wolf) -> None:
    require_owner(wolf, me, name)
    binned = await shelf.discard(wolf.settings, wolf.registry, wolf.jobs, wolf.archive, name)
    wolf.sharing.forget(name)
    wolf.changes.tell("projects")
    log.info("project %s moved to %s", name, binned)


@router.post("/sessions", status_code=201)
async def open_session(request: SessionRequest, me: Me, wolf: Wolf) -> SessionInfo:
    if request.project is not None:
        require_project(wolf, me, request.project)
    workspace = wolf.workspaces.make() if request.project is None else None
    try:
        spec = spec_for(wolf.settings, request, workspace)
        session = LiveSession(request.project, spec, wolf.engine.open, owner=me)
        await session.connect()
    except Exception:
        if workspace is not None:
            await wolf.workspaces.erase(workspace)
        raise
    wolf.registry.add(session)
    return session.info


@router.get("/sessions")
async def sessions(me: Me, wolf: Wolf) -> list[SessionInfo]:
    seen = (one for one in wolf.registry.all() if wolf.sharing.sees(me, one.project, one.owner))
    newest = sorted(seen, key=lambda session: session.active_at, reverse=True)
    return [session.seen_by(me) for session in newest]


@router.get("/sessions/{session_id}")
async def session(session: Reached, me: Me) -> SessionInfo:
    return session.seen_by(me)


@router.patch("/sessions/{session_id}")
async def change_session(
    session: Reached, change: SessionChange, me: Me, wolf: Wolf
) -> SessionInfo:
    if change.title is not None:
        session.rename(change.title)
    if change.archived is not None:
        session.archive(change.archived)
    # A name is only a name: the engine is let go for what the session runs on, and nothing else.
    if change.model or change.effort or change.browser is not None:
        # What is not named stays as the session has it.
        wanted = SessionRequest(
            project=session.project,
            model=change.model or session.spec.model,
            effort=change.effort or session.spec.effort,
            browser=session.info.browser if change.browser is None else change.browser,
        )
        await session.change(spec_for(wolf.settings, wanted, session.spec.cwd))
    return session.seen_by(me)


@router.delete("/sessions/{session_id}", status_code=204)
async def close_session(session: Reached, wolf: Wolf) -> None:
    await closing.close(wolf, session.id)


@router.post("/sessions/{session_id}/media", status_code=201)
async def attach(session: Reached, request: Request, name: str = "") -> Media:
    """Takes one file, as the body of the request, to attach to a prompt by the id returned."""
    mime = request.headers.get("content-type", "application/octet-stream").split(";")[0]
    return session.upload(mime, name, await request.body())


@router.get("/sessions/{session_id}/media/{media_id}")
async def media(session: Reached, media_id: str) -> FileResponse:
    """Read from disk a part at a time, and in the parts a player asks for to seek."""
    known, path = session.media(media_id)
    return FileResponse(
        path,
        media_type=known.mime,
        # A browser that saves it gives it the name it came with.
        filename=known.name or media_id,
        content_disposition_type="inline",
        headers={
            # It came from wherever the agent looked: shown, never run as a page of this site.
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
            "x-content-type-options": "nosniff",
            # Its id names these bytes and no others.
            "cache-control": "private, max-age=31536000, immutable",
        },
    )


@router.get("/sessions/{session_id}/frames/{seq}", response_model=Frame)
async def frame(session: Reached, seq: int) -> Response:
    """One frame of the transcript, whole: what a brief stream cut of it."""
    line = await session.frame(seq)
    return Response(line, media_type="application/json")


@router.post("/sessions/{session_id}/commands", status_code=202)
async def command(
    session: Reached, command: Annotated[Command, Body()], me: Me, wolf: Wolf, device: From = ""
) -> None:
    if isinstance(command, Prompt):
        command = command.model_copy(update={"author": me})
    await session.send(command)
    if isinstance(command, Prompt):
        _written(session, wolf, device)


@router.post("/sessions/{session_id}/rewind", status_code=202)
async def rewind(
    session: Reached, request: RewindRequest, me: Me, wolf: Wolf, device: From = ""
) -> None:
    await session.rewind(request, me)
    _written(session, wolf, device)


@router.post("/sessions/{session_id}/version", status_code=202)
async def version(session: Reached, request: VersionRequest) -> None:
    await session.show(request)


@router.post("/sessions/{session_id}/wake", status_code=202)
async def wake(session: Reached) -> None:
    """A person is writing to the session: its engine is started before the prompt is sent."""
    await session.wake()


def _written(session: LiveSession, wolf: Wolf, device: str) -> None:
    """A person wrote to the session, from that device. Archived, it and its project are taken
    back to work."""
    wolf.herald.devices.wrote(device, session.id)
    if session.archived:
        session.archive(False)
    if session.project is not None and session.project in wolf.archive:
        wolf.archive.mark(session.project, False)
        wolf.changes.tell("projects")


def job_for(wolf: Context, person: str, job_id: str) -> Job:
    job = wolf.jobs.get(job_id)
    if not wolf.sharing.reaches(person, job.project):
        raise ApiError(404, "job_not_found", f"No job {job_id}.")
    return job


@router.get("/jobs")
async def jobs(me: Me, wolf: Wolf) -> list[Job]:
    return [job for job in wolf.jobs.all() if wolf.sharing.reaches(me, job.project)]


@router.patch("/jobs/{job_id}")
async def change_job(job_id: str, change: JobChange, me: Me, wolf: Wolf) -> Job:
    job = job_for(wolf, me, job_id)
    return wolf.jobs.change(job.id, paused=change.paused, model=change.model, effort=change.effort)


@router.delete("/jobs/{job_id}", status_code=204)
async def delete_job(job_id: str, me: Me, wolf: Wolf) -> None:
    wolf.jobs.delete(job_for(wolf, me, job_id).id)


@router.get("/working")
async def working(wolf: Wolf) -> bool:
    """Whether anybody's session is at work, in a turn or beside it: what a restart would cut."""
    return any(session.working or session.background for session in wolf.registry.all())


@router.get("/usage")
async def usage(wolf: Wolf) -> UsageStatus:
    # Every open page asks, every half minute, and a measurement starts a process. While
    # turns run they report their own usage; with none running, the account barely moves.
    fresh = USAGE_FRESH_WORKING if await working(wolf) else USAGE_FRESH_IDLE
    await wolf.engine.measure(fresh=fresh)
    guard = wolf.engine.guard
    return UsageStatus(
        usage=guard.last,
        limits={name: guard.allowed(name) for name in guard.limits},
        ceilings=dict(guard.limits),
    )


@router.get("/options")
async def options(wolf: Wolf) -> Options:
    models = await wolf.engine.models()
    offered = {model.id: model.efforts for model in models}
    return Options(
        models=models,
        model=wolf.settings.model,
        effort=wolf.settings.effort,
        # A level only stands where the login has its model and that model takes its effort.
        levels=[level for level in LEVELS if level.effort in offered.get(level.model, [])],
        browsers=list(wolf.settings.browsers or {}),
        browser=wolf.settings.default_browser,
        watchable=wolf.browser is not None,
        terminal=wolf.terminals is not None,
        voice=wolf.voice is not None,
        speech=wolf.speaker is not None,
    )


@router.delete("/machine/sessions/{session_id}/processes", status_code=204)
async def end_processes(session_id: str, me: Me, wolf: Wolf) -> None:
    """Ends what a session runs while it does not work: its engine, which starts again at its
    next prompt, and whatever it left running. Of a session closed, what it left behind."""
    if all(one.id != session_id for one in wolf.registry.all()):
        if ended := await leftovers.end(session_id):
            log.info("ended %d processes a closed session %s left running", ended, session_id)
        return
    session = session_for(wolf, me, session_id)
    if session.state == "busy":
        raise ApiError(409, "session_busy", "The session is working: stop its turn first.")
    await session.rest(0, quiet=False)
    await session.end_leftovers()


@router.get("/analytics", response_model=Analytics)
async def analytics(me: Me, wolf: Wolf, request: Request) -> Response:
    # A few hundred kilobytes of JSON, asked for every minute by a page that may be far away.
    body = await wolf.analyst.analytics(lambda project: wolf.sharing.reaches(me, project))
    if "gzip" not in request.headers.get("accept-encoding", ""):
        return Response(body, media_type="application/json")
    return Response(
        gzip.compress(body, compresslevel=5),
        media_type="application/json",
        headers={"content-encoding": "gzip", "vary": "accept-encoding"},
    )
