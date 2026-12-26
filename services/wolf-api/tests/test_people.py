"""Who gets in."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from wolf_agent.fake import FakeEngine
from wolf_agent.guarded import GuardedEngine
from wolf_agent.usage import UsageGuard
from wolf_api.app import create_app
from wolf_api.auth import COOKIE, LIFETIME, hash_password
from wolf_api.errors import ApiError
from wolf_api.people.accounts import People
from wolf_api.people.database import connect
from wolf_api.people.logins import Logins
from wolf_api.people.sharing import Sharing
from wolf_api.settings import Settings
from wolf_contracts.api import PersonChange

# Lines from the film, not secrets.
PASSWORD = "lots of cream, lots of sugar"  # noqa: S105
HERS = "royale with cheese"
MIA = "mia@example.com"


@pytest.fixture
def admin(engine: FakeEngine, tmp_path: Path) -> Iterator[TestClient]:
    for name in ("car", "house"):
        (tmp_path / "projects" / name).mkdir(parents=True)
    settings = Settings(
        projects_root=tmp_path / "projects",
        data_dir=tmp_path / "data",
        password_hash=hash_password(PASSWORD),
        secret="pretty please",  # noqa: S106
    )
    guarded = GuardedEngine(engine, UsageGuard(limits={"five_hour": 0.8}))
    with TestClient(create_app(guarded, settings)) as running:
        assert running.post("/login", json={"password": PASSWORD}).status_code == 200
        me = {"name": "Winston", "email": "wolf@example.com"}
        assert running.patch("/me", json=me).json()["name"] == "Winston"
        yield running


def browser(admin: TestClient) -> TestClient:
    """Another browser on the same deployment, with nobody logged in."""
    other = TestClient(admin.app, headers={"user-agent": "Another browser"})
    other.portal = admin.portal
    return other


def invited(admin: TestClient, email: str = MIA) -> str:
    made = admin.post("/people", json={"email": email})
    assert made.status_code == 201, made.text
    return str(made.json()["token"])


def joined(admin: TestClient, email: str = MIA, name: str = "Mia") -> tuple[TestClient, str]:
    theirs = browser(admin)
    joining = {"token": invited(admin, email), "name": name, "password": HERS}
    access = theirs.post("/join", json=joining).json()
    return theirs, access["person"]["id"]


@pytest.fixture
def mia(admin: TestClient) -> TestClient:
    return joined(admin)[0]


def code(response: Any) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


def test_an_invitation_lets_one_person_in_once(admin: TestClient) -> None:
    token, theirs = invited(admin), browser(admin)
    assert theirs.post("/invitation", json={"token": token}).json()["email"] == MIA
    short = {"token": token, "name": "Mia", "password": "short"}
    assert theirs.post("/join", json=short).status_code == 422
    access = theirs.post("/join", json=short | {"password": HERS}).json()
    assert (access["authenticated"], access["person"]["name"]) == (True, "Mia")
    again = browser(admin).post("/join", json=short | {"password": HERS})
    assert code(again) == (404, "invitation_not_found")


def test_each_comes_in_with_their_own_address_and_password(
    admin: TestClient, mia: TestClient
) -> None:
    theirs = browser(admin)
    assert theirs.get("/access").json()["shared"] is True
    for email, password in ((MIA, PASSWORD), ("", HERS), ("nobody@example.com", HERS)):
        attempt = {"email": email, "password": password}
        assert code(theirs.post("/login", json=attempt)) == (401, "wrong_password")
    entered = theirs.post("/login", json={"email": " MIA@example.com ", "password": HERS})
    assert entered.json()["person"]["name"] == "Mia"


def test_wrong_passwords_for_one_person_do_not_shut_the_others_out(
    admin: TestClient, mia: TestClient
) -> None:
    theirs = browser(admin)
    for _ in range(5):
        theirs.post("/login", json={"email": MIA, "password": "wrong"})
    right = theirs.post("/login", json={"email": MIA, "password": HERS})
    assert code(right) == (429, "too_many_attempts")
    assert theirs.post("/login", json={"password": PASSWORD}).status_code == 200


def test_only_the_administrator_brings_people_in_and_out(
    admin: TestClient, mia: TestClient
) -> None:
    for refused in (
        mia.post("/people", json={"email": "jules@example.com"}),
        mia.post("/people/admin/invitation"),
        mia.delete("/people/admin"),
    ):
        assert code(refused) == (403, "not_the_admin")
    assert code(admin.delete("/people/admin")) == (409, "is_admin")
    assert code(admin.post("/people", json={"email": MIA})) == (409, "person_exists")


def test_a_browser_turned_away_is_out_at_once_with_what_it_had_open(
    admin: TestClient,
) -> None:
    lost = browser(admin)
    lost.post("/login", json={"password": PASSWORD})
    entries = admin.get("/me/logins").json()
    assert sorted((one["agent"], one["current"]) for one in entries) == [
        ("Another browser", False),
        ("testclient", True),
    ]
    [other] = [one["id"] for one in entries if not one["current"]]
    with lost.websocket_connect("/changes") as changes:
        assert admin.delete(f"/me/logins/{other}").status_code == 204
        with pytest.raises(WebSocketDisconnect) as closed:
            changes.receive_json()
        assert closed.value.code == 4401
    assert lost.get("/projects").status_code == 401
    assert admin.get("/projects").status_code == 200


def test_a_copied_cookie_is_worth_nothing_after_logging_out(admin: TestClient) -> None:
    copied = browser(admin)
    copied.cookies.set(COOKIE, admin.cookies[COOKIE])
    assert copied.get("/projects").status_code == 200
    admin.post("/logout")
    assert copied.get("/projects").status_code == 401


def test_a_new_password_asks_for_the_old_and_turns_the_other_browsers_away(
    admin: TestClient, mia: TestClient
) -> None:
    other = browser(admin)
    other.post("/login", json={"email": MIA, "password": HERS})
    wanted = {"password": "five dollar milkshake"}
    assert code(mia.patch("/me", json=wanted)) == (403, "wrong_password")
    assert mia.patch("/me", json=wanted | {"current": HERS}).status_code == 200
    assert (mia.get("/projects").status_code, other.get("/projects").status_code) == (200, 401)


def test_a_project_renamed_owes_nothing_to_one_that_had_its_name_before() -> None:
    database = connect()
    people = People(database)
    people.change("admin", PersonChange(email="wolf@example.com"))
    mia, jules = (people.invite(f"{name}@example.com").person.id for name in ("mia", "jules"))
    sharing = Sharing(database)
    sharing.take("van", jules)
    sharing.share("van", mia)
    sharing.take("car", mia)
    sharing.moved("car", "van")
    assert (sharing.owner("van"), sharing.members("van")) == (mia, [])
    assert sharing.owner("car") == "admin"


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
