"""Whose each project is, and who else it is shared with."""

import sqlite3
from collections import defaultdict

from wolf_contracts.engine import ADMIN


class Sharing:
    """A project nobody is written down for is the administrator's: so is a directory put under
    the root by hand, and every project of a deployment from before it had people.

    What the database holds is also held here: every session of every list is asked about."""

    def __init__(self, database: sqlite3.Connection) -> None:
        self._db = database
        self._owners: dict[str, str] = dict(
            map(tuple, database.execute("SELECT project, person FROM owners"))
        )
        self._members: defaultdict[str, list[str]] = defaultdict(list)
        for project, person in database.execute("SELECT project, person FROM members"):
            self._members[project].append(person)

    def owner(self, project: str) -> str:
        return self._owners.get(project, ADMIN)

    def members(self, project: str) -> list[str]:
        return list(self._members.get(project, ()))

    def reaches(self, person: str, project: str) -> bool:
        return self.owner(project) == person or person in self._members.get(project, ())

    def sees(self, person: str, project: str | None, owner: str) -> bool:
        """Whether a person sees a session `owner` opened there. A temporary chat has no project
        to share it through."""
        return owner == person if project is None else self.reaches(person, project)

    def take(self, project: str, person: str) -> None:
        """A new project is of whoever made it, whatever was known of another by that name."""
        self.forget(project)
        if person != ADMIN:
            with self._db:
                self._db.execute("INSERT INTO owners VALUES (?, ?)", (project, person))
            self._owners[project] = person

    def share(self, project: str, person: str) -> None:
        if not self.reaches(person, project):
            with self._db:
                self._db.execute("INSERT INTO members VALUES (?, ?)", (project, person))
            self._members[project].append(person)

    def unshare(self, project: str, person: str) -> None:
        if person in self._members.get(project, ()):
            with self._db:
                self._db.execute(
                    "DELETE FROM members WHERE project = ? AND person = ?", (project, person)
                )
            self._members[project].remove(person)

    def give(self, project: str, person: str) -> None:
        """Whoever it is shared with owns it from now on, and whoever did works in it with them."""
        before = self.owner(project)
        members = [one for one in self.members(project) if one != person] + [before]
        self.take(project, person)
        for member in members:
            self.share(project, member)

    def moved(self, project: str, new: str) -> None:
        self.forget(new)
        with self._db:
            self._db.execute("UPDATE owners SET project = ? WHERE project = ?", (new, project))
            self._db.execute("UPDATE members SET project = ? WHERE project = ?", (new, project))
        if project in self._owners:
            self._owners[new] = self._owners.pop(project)
        if project in self._members:
            self._members[new] = self._members.pop(project)

    def forget(self, project: str) -> None:
        with self._db:
            self._db.execute("DELETE FROM owners WHERE project = ?", (project,))
            self._db.execute("DELETE FROM members WHERE project = ?", (project,))
        self._owners.pop(project, None)
        self._members.pop(project, None)

    def left(self, person: str) -> None:
        """What was theirs goes to the administrator."""
        with self._db:
            self._db.execute("DELETE FROM owners WHERE person = ?", (person,))
            self._db.execute("DELETE FROM members WHERE person = ?", (person,))
        self._owners = {project: one for project, one in self._owners.items() if one != person}
        for members in self._members.values():
            if person in members:
                members.remove(person)
