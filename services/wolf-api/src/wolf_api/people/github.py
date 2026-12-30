"""Whom each session acts for in git and on GitHub.

A directory a person, laid out as `wolf_agent.coauthor` reads it, and a link a session, moved to
whoever it works for.
"""

import contextlib
import os
import tempfile
from pathlib import Path

from wolf_agent.coauthor import GH_CONFIG, GIT_CONFIG
from wolf_api.errors import ApiError
from wolf_api.files import write_whole
from wolf_api.people.accounts import People
from wolf_contracts.engine import ADMIN

HOST = "github.com"
# Held where a login would be: with none, the CLI looks for one in the keyring of the machine.
NOBODY = f"""{HOST}:
    git_protocol: https
    users:
        not-connected:
            oauth_token: not-connected
    user: not-connected
    oauth_token: not-connected
"""
REFUSED = "GitHub is not connected for the person who asked for this: they do it in their settings."
NO_HELPER = f"!f() {{ echo '{REFUSED}' >&2; echo quit=1; }}; f"


def _quoted(value: str) -> str:
    kept = "".join(mark for mark in value if mark.isprintable())
    return '"' + kept.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _git_config(name: str, email: str, helper: str, signs: bool) -> str:
    """Over what the machine and the repository say. An address of SSH would go out with the key
    of the machine, whoever asked: it is reached over HTTPS, with the login of the person."""
    lines = ["[user]", f"name = {_quoted(name)}", f"email = {_quoted(email)}"]
    for host in (HOST, f"gist.{HOST}"):
        lines += [f'[credential "https://{host}"]', "helper =", f"helper = {_quoted(helper)}"]
        lines += [f'[url "https://{host}/"]']
        lines += [f"insteadOf = git@{host}:", f"insteadOf = ssh://git@{host}/"]
    if not signs:
        # The key of the machine is not theirs.
        lines += ["[commit]", "gpgSign = false", "[tag]", "gpgSign = false"]
    return "\n".join(lines) + "\n"


def _machine_login() -> Path:
    """Where the GitHub CLI keeps the login of the machine."""
    if own := os.environ.get("GH_CONFIG_DIR"):
        return Path(own).resolve()
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "gh"


def typed_in(session: str) -> str:
    """What the terminal of a session goes by: whoever types there need not be whom its agent
    works for."""
    return f"{session}-terminal"


class GitHub:
    def __init__(self, root: Path, people: People) -> None:
        # Whole: git reads it from the directory of a project.
        self._root, self._people = root.resolve(), people
        # The links last as long as the engines given them: no longer than this process.
        self._links = tempfile.TemporaryDirectory(prefix="mr-wolf-acting-")

    def close(self) -> None:
        self._links.cleanup()

    def of(self, session: str) -> Path:
        """What a session is given as the directory it acts from, for as long as it lives."""
        return Path(self._links.name) / session

    def act(self, session: str, person: str) -> None:
        """From here on, what the session does in git is that person's."""
        self._describe(person)
        link = self.of(session)
        link.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fresh = link.with_name(f"{session}.new")
        fresh.unlink(missing_ok=True)
        fresh.symlink_to(self._home(person))
        fresh.replace(link)

    def leave(self, session: str) -> None:
        self.of(session).unlink(missing_ok=True)

    def _home(self, person: str) -> Path:
        return self._root / "people" / person

    def _name(self, person: str) -> str:
        with contextlib.suppress(ApiError):
            return self._people.get(person).name or "Somebody"
        return "Somebody"

    def _describe(self, person: str) -> None:
        """Lays out the directory of a person as they stand now."""
        home = self._home(person)
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        login = home / GH_CONFIG
        if person == ADMIN:
            # The machine is theirs, and so is its login.
            config = ""
            if not login.is_symlink():
                login.symlink_to(_machine_login())
        else:
            # Not the address they come in with: a commit may end where anybody reads it.
            config = _git_config(
                self._name(person), f"{person}@mr-wolf.invalid", NO_HELPER, signs=False
            )
            if not login.exists():
                login.mkdir(mode=0o700)
                (login / "hosts.yml").write_text(NOBODY)
        write_whole(home / GIT_CONFIG, config)
