"""How people come in and say who they are."""

from fastapi import APIRouter, Depends, Request, Response

from wolf_api.context import Context, Me, Wolf, require_login, token_of
from wolf_api.errors import ApiError
from wolf_api.routes import let_in
from wolf_contracts.api import (
    Access,
    Address,
    Entry,
    Invitation,
    Joining,
    Person,
    PersonChange,
    Ticket,
)
from wolf_contracts.engine import ADMIN

door = APIRouter()
router = APIRouter(dependencies=[Depends(require_login)])


async def require_admin(me: Me) -> None:
    if me != ADMIN:
        raise ApiError(403, "not_the_admin", "Only the administrator can do that.")


ADMIN_ONLY = [Depends(require_admin)]


def _with_login(wolf: Context) -> None:
    if not wolf.settings.login:
        raise ApiError(409, "no_login", "Set a password first: ./wolf password.")


@door.post("/invitation")
async def invitation(ticket: Ticket, wolf: Wolf) -> Person:
    """Whose invitation it is. In a body: an address would leave it in the logs."""
    return wolf.people.invited(ticket.token)


@door.post("/join")
async def join(joining: Joining, request: Request, response: Response, wolf: Wolf) -> Access:
    person = wolf.people.join(joining)
    # With a password forgotten, whoever had the last one is out.
    await wolf.logins.close_all(person)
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
    """They are out at once."""
    wolf.people.remove(person)
    await wolf.logins.close_all(person)
    wolf.changes.tell("people")


@router.patch("/me")
async def change(change: PersonChange, me: Me, request: Request, wolf: Wolf) -> Person:
    person = wolf.people.change(me, change)
    if change.password is not None:
        await wolf.logins.close_all(me, but=token_of(request))
    wolf.changes.tell("people")
    return person


@router.get("/me/logins")
async def logins(me: Me, request: Request, wolf: Wolf) -> list[Entry]:
    return wolf.logins.all(me, token_of(request))


@router.delete("/me/logins/{entry}", status_code=204)
async def close(entry: str, me: Me, wolf: Wolf) -> None:
    await wolf.logins.close(me, entry)
