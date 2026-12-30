"""How people come in, say who they are and share their projects."""

from fastapi import APIRouter, Depends, Request, Response

from wolf_api import closing
from wolf_api.context import (
    ADMIN_ONLY,
    Context,
    Me,
    Wolf,
    require_login,
    require_owner,
    token_of,
)
from wolf_api.errors import ApiError
from wolf_api.people.github import GitHub
from wolf_api.people.logins import entry_of
from wolf_api.routes import let_in, project_of
from wolf_contracts.api import (
    Access,
    Address,
    Entry,
    GitHubAccount,
    Invitation,
    Joining,
    Person,
    PersonChange,
    Project,
    Shared,
    Ticket,
)
from wolf_contracts.engine import ADMIN

door = APIRouter()
router = APIRouter(dependencies=[Depends(require_login)])


def _with_login(wolf: Context) -> None:
    if not wolf.settings.login:
        raise ApiError(409, "no_login", "Set a password first: ./wolf password.")


def _hand_over(wolf: Context, person: str, to: str, project: str | None = None) -> None:
    """The sessions and the jobs of a person, in one project or in all, are of somebody else: so
    is what they spend from now on."""
    wolf.jobs.hand_over(person, to, project)
    for session in wolf.registry.all():
        if session.owner == person and session.project and project in (None, session.project):
            session.hand_over(to)


@door.post("/invitation")
async def invitation(ticket: Ticket, wolf: Wolf) -> Person:
    """Whose invitation it is. In a body: an address would leave it in the logs."""
    return wolf.people.invited(ticket.token)


@door.post("/join")
async def join(joining: Joining, request: Request, response: Response, wolf: Wolf) -> Access:
    person = wolf.people.join(joining)
    # With a password forgotten, whoever had the last one is out.
    await wolf.logins.close_all(person)
    wolf.herald.devices.drop_all(person)
    wolf.changes.tell("people")
    return let_in(wolf, person, request, response)


@router.get("/people")
async def people(wolf: Wolf) -> list[Person]:
    return wolf.people.all()


@router.post("/people", status_code=201, dependencies=ADMIN_ONLY)
async def invite(address: Address, wolf: Wolf) -> Invitation:
    _with_login(wolf)
    made = wolf.people.invite(address.email)
    wolf.changes.tell("people")
    return made


@router.post("/people/{person}/invitation", status_code=201, dependencies=ADMIN_ONLY)
async def readmit(person: str, wolf: Wolf) -> Invitation:
    return wolf.people.readmit(person)


@router.delete("/people/{person}", status_code=204, dependencies=ADMIN_ONLY)
async def remove(person: str, wolf: Wolf) -> None:
    """They are out at once. Their projects, sessions and jobs are the administrator's; their
    temporary chats, nobody's."""
    wolf.people.remove(person)
    await wolf.logins.close_all(person)
    wolf.herald.devices.drop_all(person)
    if wolf.github is not None:
        await wolf.github.forget(person)
    wolf.sharing.left(person)
    for session in wolf.registry.all():
        if session.owner == person and session.project is None:
            await closing.close(wolf, session.id)
    _hand_over(wolf, person, ADMIN)
    for what in ("people", "projects", "sessions"):
        wolf.changes.tell(what)


@router.patch("/me")
async def change(change: PersonChange, me: Me, request: Request, wolf: Wolf) -> Person:
    person = wolf.people.change(me, change)
    if change.password is not None:
        token = token_of(request)
        await wolf.logins.close_all(me, but=token)
        wolf.herald.devices.drop_all(me, but=entry_of(token))
    wolf.changes.tell("people")
    return person


@router.get("/me/logins")
async def logins(me: Me, request: Request, wolf: Wolf) -> list[Entry]:
    return wolf.logins.all(me, token_of(request))


@router.delete("/me/logins/{entry}", status_code=204)
async def close(entry: str, me: Me, wolf: Wolf) -> None:
    await wolf.logins.close(me, entry)
    wolf.herald.devices.drop_from(entry)


def _github(wolf: Context) -> GitHub:
    if wolf.github is None:
        raise ApiError(409, "no_data_dir", "Set WOLF_DATA_DIR: there is nowhere to keep a login.")
    return wolf.github


@router.get("/me/github")
async def github(me: Me, wolf: Wolf) -> GitHubAccount:
    return _github(wolf).account(me)


@router.post("/me/github", status_code=201)
async def connect_github(me: Me, wolf: Wolf) -> GitHubAccount:
    """Starts it: the code is typed on GitHub, and `people` is told as changed once it ends."""
    return await _github(wolf).connect(me)


@router.delete("/me/github", status_code=204)
async def disconnect_github(me: Me, wolf: Wolf) -> None:
    """Takes the login out of here, or gives up one under way. GitHub lists it until the person
    takes it out there too."""
    await _github(wolf).disconnect(me)


@router.post("/projects/{name}/members", status_code=201)
async def share(name: str, address: Address, me: Me, wolf: Wolf) -> Shared:
    """Shares a project with whoever has that address. The administrator also brings in people
    who are new here."""
    require_owner(wolf, me, name)
    _with_login(wolf)
    person, made = wolf.people.find(address.email), None
    if person is None:
        if me != ADMIN:
            raise ApiError(404, "nobody_there", "Nobody here has that address.")
        made = await invite(address, wolf)
        person = made.person
    wolf.sharing.share(name, person.id)
    wolf.changes.tell("projects")
    wolf.changes.tell("sessions")
    return Shared(project=project_of(wolf, name), invitation=made)


@router.delete("/projects/{name}/members/{person}", status_code=204)
async def unshare(name: str, person: str, me: Me, wolf: Wolf) -> None:
    """Whoever owns it takes anybody out; anybody else, only themselves."""
    if person != me:
        require_owner(wolf, me, name)
    if person in wolf.sharing.members(name):
        wolf.sharing.unshare(name, person)
        _hand_over(wolf, person, wolf.sharing.owner(name), name)
    wolf.changes.tell("projects")
    wolf.changes.tell("sessions")


@router.put("/projects/{name}/owner/{person}")
async def give(name: str, person: str, me: Me, wolf: Wolf) -> Project:
    """Makes a member the owner, of what its last one had in it too. That one stays, a member."""
    require_owner(wolf, me, name)
    if person not in wolf.sharing.members(name):
        raise ApiError(409, "not_a_member", "Share the project with them first.")
    wolf.sharing.give(name, person)
    _hand_over(wolf, me, person, name)
    wolf.changes.tell("projects")
    wolf.changes.tell("sessions")
    return project_of(wolf, name)
