"""Who gets in."""

import pytest

from wolf_api.auth import LIFETIME
from wolf_api.errors import ApiError
from wolf_api.people.accounts import People
from wolf_api.people.database import connect
from wolf_api.people.logins import Logins
from wolf_contracts.api import PersonChange

MIA = "mia@example.com"


def test_a_new_password_of_the_administrator_turns_their_browsers_away() -> None:
    database = connect()
    People(database, "one")
    logins = Logins(database)
    token = logins.open("admin", "A browser")
    People(database, "one")
    assert logins.person(token) == "admin"
    People(database, "another")
    assert logins.person(token) is None


def test_an_invitation_and_a_login_grow_old() -> None:
    now = [1000.0]
    database = connect()
    people = People(database, clock=lambda: now[0])
    people.change("admin", PersonChange(email="wolf@example.com"))
    logins = Logins(database, clock=lambda: now[0])
    invitation, token = people.invite(MIA), logins.open("admin", "A browser")
    now[0] = invitation.expires_at - 1
    assert people.invited(invitation.token).email == MIA and logins.person(token) == "admin"
    now[0] += 1
    with pytest.raises(ApiError, match="too old"):
        people.invited(invitation.token)
    now[0] = 1000 + LIFETIME
    assert logins.person(token) is None
