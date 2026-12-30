"""The account of GitHub each person connects, and whom each session acts for in git.

A directory a person, laid out as `wolf_agent.coauthor` reads it, and a link a session, moved to
whoever it works for. The GitHub CLI does the login and keeps its token in there.
"""

import asyncio
import contextlib
import json
import os
import re
import shutil
import signal
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from wolf_agent.coauthor import GH_CONFIG, GIT_CONFIG
from wolf_api.errors import ApiError
from wolf_api.files import write_whole
from wolf_api.people.accounts import People
from wolf_contracts.api import GitHubAccount
from wolf_contracts.engine import ADMIN

HOST = "github.com"
# Whose the login of a person is, beside it.
ACCOUNT = Path(GH_CONFIG) / "account.json"
ADDRESS = f"https://{HOST}/login/device"
CODE = re.compile(rb"\b[A-Z0-9]{4}-[A-Z0-9]{4}\b")
# How long GitHub has to give a code, and the person to type it, in seconds.
GIVEN_WITHIN = 20
TYPED_WITHIN = 900
# These win over every login the CLI keeps.
TOKENS = ("GH_TOKEN", "GITHUB_TOKEN")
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
CLI_HELPER = "!gh auth git-credential"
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


def _clear(path: Path) -> None:
    if path.is_symlink():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def typed_in(session: str) -> str:
    """What the terminal of a session goes by: whoever types there need not be whom its agent
    works for."""
    return f"{session}-terminal"


def _stop(process: asyncio.subprocess.Process) -> None:
    # Once it ended, its number may be that of another.
    if process.returncode is None:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)


@dataclass(frozen=True)
class _Login:
    """One under way: the CLI waits for the person to type the code."""

    code: str
    process: asyncio.subprocess.Process
    ending: asyncio.Task[None]


class GitHub:
    def __init__(self, root: Path, people: People, changed: Callable[[], None]) -> None:
        # Whole: git reads it from the directory of a project.
        self._root, self._people, self._changed = root.resolve(), people, changed
        self._logins: dict[str, _Login] = {}
        # The links last as long as the engines given them: no longer than this process.
        self._links = tempfile.TemporaryDirectory(prefix="mr-wolf-acting-")

    def account(self, person: str) -> GitHubAccount:
        if login := self._logins.get(person):
            return GitHubAccount(state="connecting", code=login.code, address=ADDRESS)
        if known := self._known(person):
            return GitHubAccount(state="connected", login=known["login"])
        return GitHubAccount(state="disconnected" if shutil.which("gh") else "unavailable")

    async def connect(self, person: str) -> GitHubAccount:
        """Has GitHub give a code. The login ends by itself once the person types it there."""
        program = shutil.which("gh")
        if program is None:
            raise ApiError(409, "no_github_cli", "The server needs the GitHub CLI, `gh`.")
        await self._abandon(person)
        fresh = self._home(person) / "fresh"
        _clear(fresh)
        fresh.mkdir(mode=0o700, parents=True)
        process = await self._cli(
            program, fresh, "auth", "login", "--hostname", HOST, "--git-protocol", "https",
            "--web", "--insecure-storage", "--scopes", "workflow",
        )  # fmt: skip
        try:
            async with asyncio.timeout(GIVEN_WITHIN):
                code = await self._code(process)
        except BaseException as error:
            _stop(process)
            if isinstance(error, TimeoutError):
                raise ApiError(502, "github_unreachable", "GitHub gave no code.") from None
            raise
        ending = asyncio.create_task(self._end(person, program, process, fresh))
        self._logins[person] = _Login(code, process, ending)
        return self.account(person)

    async def disconnect(self, person: str) -> None:
        await self._abandon(person)
        home = self._home(person)
        _clear(home / GH_CONFIG)
        if home.exists():
            self._describe(person)

    async def forget(self, person: str) -> None:
        """Nothing is left of somebody who goes."""
        await self._abandon(person)
        _clear(self._home(person))

    async def close(self) -> None:
        for person in list(self._logins):
            await self._abandon(person)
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

    def _known(self, person: str) -> dict[str, str] | None:
        try:
            known: dict[str, str] = json.loads((self._home(person) / ACCOUNT).read_text())
        except FileNotFoundError:
            return None
        return known

    def _name(self, person: str) -> str:
        with contextlib.suppress(ApiError):
            return self._people.get(person).name or "Somebody"
        return "Somebody"

    def _describe(self, person: str) -> None:
        """Lays out the directory of a person as they stand now."""
        home = self._home(person)
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        login, known = home / GH_CONFIG, self._known(person)
        if known:
            # The address GitHub gives every account to sign commits with, and hides theirs.
            email = f"{known['id']}+{known['login']}@users.noreply.{HOST}"
            config = _git_config(known["name"], email, CLI_HELPER, signs=person == ADMIN)
        elif person == ADMIN:
            # The machine is theirs: until they connect another, so is its login.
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

    async def _cli(self, program: str, login: Path, *args: str) -> asyncio.subprocess.Process:
        env = {name: value for name, value in os.environ.items() if name not in TOKENS}
        # It shows no page on the server, and leaves the git configuration of its user alone.
        env |= {"GH_CONFIG_DIR": str(login), "GH_BROWSER": "true"}
        env |= {"GIT_CONFIG_GLOBAL": str(login / GIT_CONFIG)}
        return await asyncio.create_subprocess_exec(
            program,
            *args,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
            start_new_session=True,
        )

    async def _code(self, process: asyncio.subprocess.Process) -> str:
        said = b""
        assert process.stderr is not None
        async for line in process.stderr:
            said += line
            if found := CODE.search(line):
                return found[0].decode()
        why = said.decode(errors="replace").strip()[-300:]
        raise ApiError(502, "github_unreachable", f"GitHub gave no code. {why}".strip())

    async def _end(
        self, person: str, program: str, process: asyncio.subprocess.Process, fresh: Path
    ) -> None:
        try:
            async with asyncio.timeout(TYPED_WITHIN):
                await process.communicate()
                if process.returncode == 0:
                    await self._take(person, program, fresh)
        except TimeoutError:
            pass
        finally:
            self._over(person)

    async def _take(self, person: str, program: str, fresh: Path) -> None:
        """The login is good: it takes the place of the one before."""
        asking = await self._cli(program, fresh, "api", "user")
        said, _ = await asking.communicate()
        if asking.returncode != 0:
            return
        user = json.loads(said)
        account = {
            "login": user["login"],
            "id": str(user["id"]),
            "name": user["name"] or user["login"],
        }
        self._install(person, fresh, account)

    def _install(self, person: str, fresh: Path, account: dict[str, str]) -> None:
        # In one move with the login it is of.
        (fresh / ACCOUNT.name).write_text(json.dumps(account))
        login = self._home(person) / GH_CONFIG
        _clear(login)
        fresh.rename(login)
        self._describe(person)

    async def _abandon(self, person: str) -> None:
        if login := self._logins.get(person):
            login.ending.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await login.ending
            # Cancelled before it ever ran, it ended nothing.
            self._over(person)

    def _over(self, person: str) -> None:
        if login := self._logins.pop(person, None):
            _stop(login.process)
            _clear(self._home(person) / "fresh")
            self._changed()
