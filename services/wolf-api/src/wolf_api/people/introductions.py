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

    def of(self, person: str, project: str | None) -> str:
        """Who somebody is, and what they are to the project. Nothing where only one person
        comes in, who needs no telling apart, nor of somebody who left."""
        if not self._people.shared:
            return ""
        try:
            said = self._named(person)
        except ApiError:
            return ""
        roles = ["administrator of this server"] if person == ADMIN else []
        if project is not None:
            owner = self._sharing.owner(project)
            if owner == person:
                roles.append("owner of this project")
            else:
                roles.append(f"member of this project, which belongs to {self._named(owner)}")
        return ", ".join([said, " and ".join(roles)]) if roles else said

    def _named(self, person: str) -> str:
        found = self._people.get(person)
        name = " ".join((found.name or found.email).translate(MARKS).split())
        return f"“{name}”" if name else "somebody with no name yet"
