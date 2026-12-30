"""What an agent is told of the person behind a message."""

from wolf_api.errors import ApiError
from wolf_api.people.accounts import People
from wolf_api.people.sharing import Sharing
from wolf_contracts.engine import ADMIN

# A name says no more than a name: it cannot close the quotes or the note it stands in.
MARKS = str.maketrans("", "", "“”[]")


class Introductions:
    def __init__(self, people: People, sharing: Sharing) -> None:
        self._people, self._sharing = people, sharing

    def of(self, person: str, project: str | None) -> tuple[str, str]:
        """The name of somebody, and that name with what they are to the project. Nothing where
        only one person comes in, who needs no telling apart, nor of somebody who left."""
        return self.whole(person, project) if self._people.shared else ("", "")

    def whole(self, person: str, project: str | None) -> tuple[str, str]:
        """The same, for an agent that is to know them even when nobody else comes in."""
        try:
            said = self._named(person)
        except ApiError:
            return "", ""
        roles = ["administrator of this server"] if person == ADMIN else []
        if project is not None:
            owner = self._sharing.owner(project)
            if owner == person:
                roles.append("owner of this project")
            else:
                roles.append(f"member of this project, which belongs to {self._named(owner)}")
        return said, ", ".join([said, " and ".join(roles)]) if roles else said

    def _named(self, person: str) -> str:
        found = self._people.get(person)
        name = " ".join((found.name or found.email).translate(MARKS).split())
        return f"“{name}”" if name else "somebody with no name yet"


class Introduced:
    """Whom the agent of one session was introduced to, as far as its context still holds it."""

    def __init__(self) -> None:
        # By name: two people under one name are introduced each time they take turns.
        self._known: dict[str, str] = {}
        self._used = 0

    def say(self, name: str, whole: str) -> str:
        """All there is to say of somebody the first time and when it changes, then the name."""
        if self._known.get(name) == whole:
            return name
        self._known[name] = whole
        return whole

    def fills(self, used: int) -> None:
        """Takes how many tokens the context holds. Only being compacted halves it."""
        if used * 2 < self._used:
            self.forget()
        self._used = used

    def forget(self) -> None:
        self._known.clear()
