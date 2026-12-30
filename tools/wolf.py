#!/usr/bin/env python3
"""Start, stop and watch a deployment: the API as a service of this user, the web beside it."""

from __future__ import annotations

import argparse
import contextlib
import getpass
import ipaddress
import json
import os
import re
import secrets
import shutil
import ssl
import subprocess
import sys
import time
import urllib.request
from collections.abc import Callable
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
ENV = REPO / "infra" / ".env"
# What a deployment is called where the machine has one: its units carry the name.
NAME = "wolf"
RELEASE = re.compile(r"refs/tags/v(\d+)\.(\d+)\.(\d+)$")
COMPOSE = ("docker", "compose", "--env-file", str(ENV), "-f", str(REPO / "infra" / "compose.yaml"))
PORTS = ("WOLF_WEB_PORT", "WOLF_API_PORT")
WEB = REPO / "apps" / "wolf-web"
# Where the web runs: in a container behind nginx, or built here and served by the API.
MODES = ("container", "built")
LOCAL = "127.0.0.1"
# The name the web is reached by over TLS, its certificate and the key of it.
TLS = ("WOLF_WEB_NAME", "WOLF_TLS_CERT", "WOLF_TLS_KEY")
SHORTEST = 12
# What a deployment and everything its sessions run may hold, unless it says otherwise.
MEMORY = "50%"
# How long an update waits for the sessions to be done, and how often it looks.
PATIENCE, LOOKS_EVERY = 6 * 3600, 30
MEASURES = ("MemoryCurrent", "MemoryPeak", "MemoryMax")


def read_env(text: str) -> dict[str, str]:
    """The `NAME=value` lines of an environment file, as systemd and Compose both read them."""
    lines = (line for line in text.splitlines() if not line.lstrip().startswith("#"))
    pairs = (line.split("=", 1) for line in lines if "=" in line)
    return {name.strip(): value.strip() for name, value in pairs}


def problems(env: dict[str, str]) -> list[str]:
    found = []
    root = env.get("WOLF_PROJECTS_ROOT", "")
    if not root:
        found.append("WOLF_PROJECTS_ROOT is not set")
    elif not Path(root).expanduser().is_dir():
        found.append(f"WOLF_PROJECTS_ROOT is not a directory: {root}")
    if (mode := env.get("WOLF_WEB", MODES[0])) not in MODES:
        found.append(f"WOLF_WEB is {mode!r}, not one of: {', '.join(MODES)}")
    for name in PORTS:
        if not env.get(name, "").isdigit():
            found.append(f"{name} is not a port: {env.get(name, '')!r}")
    if not re.fullmatch(r"[a-z][a-z0-9-]*", name := env.get("WOLF_NAME") or NAME):
        found.append(f"WOLF_NAME is {name!r}, not lower case letters, digits and hyphens")
    if not re.fullmatch(
        r"(100|[1-9]\d?)%|[1-9]\d*[KMGT]", memory := env.get("WOLF_MEMORY") or MEMORY
    ):
        found.append(f"WOLF_MEMORY is {memory!r}, not a share such as 50% or a size such as 8G")
    if env.get("WOLF_VOICE", "") not in ("", "on", "off"):
        found.append(f"WOLF_VOICE is {env['WOLF_VOICE']!r}, not one of: on, off")
    if env.get("WOLF_AUTO_UPDATE", "") not in ("", "daily"):
        found.append(f"WOLF_AUTO_UPDATE is {env['WOLF_AUTO_UPDATE']!r}, not empty or 'daily'")
    if unset := [name for name in TLS if not env.get(name)]:
        if len(unset) < len(TLS):
            found.append(f"{', '.join(TLS)} go together: {', '.join(unset)} not set")
    else:
        for name, file in zip(TLS[1:], certificate(env), strict=True):
            if not os.access(file, os.R_OK):
                found.append(f"{name} is not a file this user can read: {file}")
    host = env.get("WOLF_WEB_HOST") or LOCAL
    try:
        beyond = not ipaddress.ip_address(host).is_loopback
    except ValueError:
        found.append(f"WOLF_WEB_HOST is not an address: {host!r}")
    else:
        if beyond and not (env.get("WOLF_PASSWORD_HASH") and env.get("WOLF_SECRET")):
            found.append(
                f"WOLF_WEB_HOST is {host}, beyond this machine, and no password is set: "
                "run `./wolf password` first"
            )
    return found


def certificate(env: dict[str, str]) -> tuple[Path, ...]:
    """The certificate and its key, or nothing for a deployment over plain HTTP."""
    return tuple(Path(file).expanduser() for name in TLS[1:] if (file := env.get(name)))


def set_env(text: str, values: dict[str, str]) -> str:
    """The file with each name set to its value: its line replaced where it was, or added."""
    left = dict(values)
    lines = []
    for line in text.splitlines():
        name = line.split("=", 1)[0].strip()
        lines.append(f"{name}={left.pop(name)}" if name in left else line)
    return "\n".join([*lines, *(f"{name}={value}" for name, value in left.items())]) + "\n"


def unit(
    repo: Path,
    path: str,
    built: bool = False,
    host: str = LOCAL,
    memory: str = MEMORY,
    tls: tuple[Path, ...] = (),
) -> str:
    """The systemd unit of the API. A `%` is systemd's own, so a real one is doubled.

    With the web built here, the API serves it too, on the address and port of the web.
    Behind the container it stays on this machine, whatever the web listens on, and it is
    the container that holds the certificate.
    """
    here = str(repo).replace("%", "%%")
    port = "${WOLF_WEB_PORT}" if built else "${WOLF_API_PORT}"
    serve = f"--host {host if built else LOCAL} --port {port}"
    if built and tls:
        cert, key = (str(file).replace("%", "%%") for file in tls)
        serve += f' --cert "{cert}" --key "{key}"'
    dist = f'Environment="WOLF_WEB_DIST={here}/apps/wolf-web/dist"\n' if built else ""
    return f"""\
[Unit]
Description=Mr. Wolf API
After=network.target

[Service]
WorkingDirectory={here}
EnvironmentFile={here}/infra/.env
# The agent runs what this user can run: it gets the PATH `wolf up` was given.
Environment="PATH={path.replace("%", "%%")}"
# Where the sessions are kept. A line in infra/.env overrides it.
Environment="WOLF_DATA_DIR={here}/data"
{dist}ExecStart="{here}/.venv/bin/wolf-api" {serve}
Restart=on-failure
# An address of a private network may not be there yet when the machine starts.
RestartSec=5
# Past this the largest process of the deployment is ended, at once: with no limit a tool
# that eats the memory fills the swap first, and the whole machine stalls with it.
MemoryMax={memory}
MemorySwapMax=0
# Ended for memory, that process dies alone: the API and the other sessions go on.
OOMPolicy=continue

[Install]
WantedBy=default.target
"""


def names(env: dict[str, str]) -> tuple[str, str]:
    """The unit of the API of this deployment, and the one its updates go by."""
    name = env.get("WOLF_NAME") or NAME
    return f"{name}-api.service", f"{name}-update"


def compose(env: dict[str, str]) -> tuple[str, ...]:
    """Compose on this deployment: one with a name of its own is a project of its own."""
    name = env.get("WOLF_NAME")
    tls = ("-f", str(REPO / "infra" / "compose.tls.yaml")) if certificate(env) else ()
    return (*COMPOSE, *tls, *(("--project-name", name) if name else ()))


def home(text: str) -> str:
    """The checkout a unit of the API runs, as the unit says it. A `%` is doubled in it."""
    found = re.search(r"^WorkingDirectory=(.*)$", text, re.MULTILINE)
    return found.group(1).replace("%%", "%") if found else ""


def update_units(repo: Path, path: str, update: str = f"{NAME}-update") -> dict[str, str]:
    """The service that moves the checkout to the latest release, and the timer that runs it."""
    here = str(repo).replace("%", "%%")
    service = f"""\
[Unit]
Description=Mr. Wolf moves to the latest release

[Service]
Type=oneshot
WorkingDirectory={here}
Environment="PATH={path.replace("%", "%%")}"
# It waits for the sessions to be done: a turn is never cut short by a release.
ExecStart="{here}/wolf" update --wait
"""
    timer = """\
[Unit]
Description=Mr. Wolf looks for a release every day

[Timer]
OnCalendar=daily
# Not every deployment at midnight, and not missed by a machine that was off.
RandomizedDelaySec=1h
Persistent=true

[Install]
WantedBy=timers.target
"""
    return {f"{update}.service": service, f"{update}.timer": timer}


def latest(refs: str) -> str | None:
    """The highest release among the tags `git ls-remote` lists."""
    found = [
        tuple(int(part) for part in match.groups())
        for line in refs.splitlines()
        if (match := RELEASE.search(line))
    ]
    return "v{}.{}.{}".format(*max(found)) if found else None


def run(*command: str, cwd: Path = REPO) -> None:
    subprocess.run(command, check=True, cwd=cwd)


def built(env: dict[str, str]) -> bool:
    return env.get("WOLF_WEB") == "built"


@cache
def itself() -> ssl.SSLContext:
    """TLS to this very machine, called by its address: the certificate is for the name, and
    a deployment must start with no DNS to ask. One for all calls: a context keeps half a
    megabyte for good, and an update that waits asks twice a minute for hours."""
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


def healthy(url: str, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2, context=itself()) as response:  # noqa: S310
                if response.status == 200:
                    return True
        except OSError:
            time.sleep(1)
    return False


def settings() -> dict[str, str]:
    if not ENV.exists():
        shutil.copy(ENV.with_name(".env.example"), ENV)
        sys.exit(f"Wrote {ENV}. Set WOLF_PROJECTS_ROOT in it, then run this again.")
    env = read_env(ENV.read_text())
    if found := problems(env):
        sys.exit(f"{ENV}:\n" + "\n".join(f"  {problem}" for problem in found))
    return env


def lingers() -> bool:
    asked = subprocess.run(
        ("loginctl", "show-user", os.environ.get("USER", ""), "--property=Linger", "--value"),
        capture_output=True,
        text=True,
    )
    return asked.stdout.strip() == "yes"


def fetch_voice() -> None:
    """A machine out of reach of the models starts all the same, and the chat lacks what they do."""
    if subprocess.run((python(), "-m", "wolf_voice.model"), cwd=REPO).returncode:
        print("The chat may not hear or speak until `./wolf up` gets the speech models.")


def up() -> None:
    env = settings()
    service, update = names(env)
    units = Path.home() / ".config" / "systemd" / "user"
    if (units / service).exists() and home((units / service).read_text()) != str(REPO):
        # Two checkouts under one name would take the service from each other.
        sys.exit(
            f"{service} runs {home((units / service).read_text())}, not this checkout. "
            "Give this one a WOLF_NAME of its own in infra/.env."
        )
    run("uv", "sync", "--frozen", "--all-packages")
    if built(env):
        run("pnpm", "install", "--frozen-lockfile", cwd=WEB)
        run("pnpm", "build", cwd=WEB)
    if env.get("WOLF_VOICE") == "on":
        fetch_voice()
    units.mkdir(parents=True, exist_ok=True)
    host = env.get("WOLF_WEB_HOST") or LOCAL
    path = os.environ["PATH"]
    for name, text in {
        service: unit(
            REPO, path, built(env), host, env.get("WOLF_MEMORY") or MEMORY, certificate(env)
        ),
        **update_units(REPO, path, update),
    }.items():
        (units / name).write_text(text)
    run("systemctl", "--user", "daemon-reload")
    run("systemctl", "--user", "enable", "--quiet", service)
    run("systemctl", "--user", "restart", service)
    daily = "enable" if env.get("WOLF_AUTO_UPDATE") else "disable"
    run("systemctl", "--user", daily, "--now", "--quiet", f"{update}.timer")
    if not built(env):
        run(*compose(env), "up", "--detach", "--build", "--quiet-pull")
    web = address(env)
    if not healthy(f"{web}/api/health", 60):
        sys.exit("It did not answer in a minute. Look at `./wolf status` and `./wolf logs`.")
    print(f"Mr. Wolf is at {public(env)}")
    if not lingers():
        print("It stops when this user logs out. To keep it up: loginctl enable-linger")


def python() -> str:
    """The Python of the workspace, with the code of the services."""
    return str(REPO / ".venv" / "bin" / "python")


def git(*arguments: str) -> str:
    done = subprocess.run(("git", *arguments), cwd=REPO, capture_output=True, text=True, check=True)
    return done.stdout.strip()


def ask(env: dict[str, str], path: str) -> Any:
    """What the API answers to its own deployment. None when it does not answer."""
    url = f"http://{LOCAL}:{env['WOLF_API_PORT']}/{path}"
    if built(env):
        url = f"{address(env)}/api/{path}"
    headers = {}
    if secret := env.get("WOLF_SECRET"):
        # The API signs its own way in: the same code that checks the cookie writes this one.
        script = "import sys; from wolf_api.auth import cookie_of, issue; "
        script += "print(f'{cookie_of(sys.argv[1])}={issue(sys.stdin.read())}')"
        signed = subprocess.run(
            (python(), "-c", script, env.get("WOLF_NAME") or NAME),
            input=secret,
            capture_output=True,
            text=True,
        )
        headers["Cookie"] = signed.stdout.strip()
    try:
        request = urllib.request.Request(url, headers=headers)  # noqa: S310 -- built here
        with urllib.request.urlopen(request, timeout=5, context=itself()) as response:  # noqa: S310
            return json.load(response)
    except OSError:
        return None


def working(env: dict[str, str]) -> bool:
    """Whether a session is in a turn, or left something running. An API that does not answer
    has none."""
    return bool(ask(env, "working"))


def at_work(env: dict[str, str]) -> str:
    """The sessions a restart would cut, by name: those the administrator sees."""
    return ", ".join(
        f"“{session['title'] or session['project']}”"
        for session in ask(env, "sessions") or []
        if session["state"] == "busy" or session.get("background")
    )


def kept(env: dict[str, str]) -> Path:
    """Where what the last update did is written down, beside the sessions."""
    return Path(env.get("WOLF_DATA_DIR") or REPO / "data").expanduser() / "update.json"


def last_update(env: dict[str, str]) -> dict[str, str]:
    try:
        return dict(json.loads(kept(env).read_text()))
    except (OSError, ValueError):
        return {}


def note(env: dict[str, str], tag: str, started: str, cuts: str = "") -> None:
    kept(env).parent.mkdir(parents=True, exist_ok=True)
    said = {"tag": tag, "started": started, "on": date.today().isoformat(), "cuts": cuts}
    kept(env).write_text(json.dumps(said))


def move(tag: str, before: str, switch: Callable[[str], None], start: Callable[[], None]) -> bool:
    """Goes to a release and starts it. One that does not start is left for where it was."""
    switch(tag)
    try:
        start()
    except subprocess.CalledProcessError:
        switch(before)
        start()
        return False
    return True


def free(busy: Callable[[], bool], patience: float, pause: Callable[[], None]) -> bool:
    """Waits until no session is working. Whether that came before patience ran out."""
    deadline = time.monotonic() + patience
    while busy():
        if time.monotonic() >= deadline:
            return False
        pause()
    return True


def later() -> None:
    """Leaves the update to the service of this user: it outlives the restart it causes,
    which a command run from a session of the deployment would not."""
    env = settings()
    run("systemctl", "--user", "start", "--no-block", f"{names(env)[1]}.service")
    print("It moves to the latest release once no session is working: `./wolf status`.")
    if waited_for := at_work(env):
        print(f"At work now: {waited_for}.")


def update(force: bool = False, wait: bool = False) -> None:
    """Moves the checkout to the latest release and restarts on it. Never backwards."""
    env = settings()
    tag = latest(git("ls-remote", "--tags", "--refs", "origin", "v*"))
    if tag is None:
        sys.exit("There is no release to move to.")
    git("fetch", "--quiet", "origin", "tag", tag)
    held = subprocess.run(("git", "merge-base", "--is-ancestor", tag, "HEAD"), cwd=REPO)
    if held.returncode == 0:
        print(f"Nothing to do: this checkout already holds {tag}.")
        return
    if git("status", "--porcelain", "--untracked-files=no"):
        sys.exit("The checkout has changes of its own. Nothing was touched.")
    last = last_update(env)
    if not force and last.get("tag") == tag and last.get("started") == "no":
        print(f"{tag} did not start here on {last['on']}. Not again: `./wolf update --force`.")
        return
    if not force and working(env):
        if not wait:
            print(f"{tag} is out, and a session is working. Not now: `./wolf update --later`.")
            return
        if not free(lambda: working(env), PATIENCE, lambda: time.sleep(LOOKS_EVERY)):
            note(env, tag, "waits", at_work(env))
            sys.exit(f"{tag} is out, and the sessions never stopped working: `./wolf status`.")
    # The command that starts a release is the one that release ships.
    started = move(
        tag,
        git("rev-parse", "HEAD"),
        lambda where: run("git", "switch", "--quiet", "--detach", where),
        lambda: run(str(REPO / "wolf"), "up"),
    )
    note(env, tag, "yes" if started else "no")
    if not started:
        sys.exit(f"{tag} did not start. Back on {git('describe', '--tags', '--always')}.")
    print(f"Now on {tag}.")


def reach(env: dict[str, str]) -> str:
    """The address to call the web on from this machine: every address means this one."""
    host = env.get("WOLF_WEB_HOST") or LOCAL
    return LOCAL if ipaddress.ip_address(host).is_unspecified else host


def address(env: dict[str, str]) -> str:
    """Where this machine calls the web."""
    return f"{'https' if certificate(env) else 'http'}://{reach(env)}:{env['WOLF_WEB_PORT']}"


def public(env: dict[str, str]) -> str:
    """Where a person opens it: by the name its certificate is for, when it has one."""
    if not certificate(env):
        return address(env)
    return f"https://{env['WOLF_WEB_NAME']}:{env['WOLF_WEB_PORT']}"


def expiry(cert: Path) -> str:
    asked = subprocess.run(
        ("openssl", "x509", "-noout", "-enddate", "-in", str(cert)), capture_output=True, text=True
    )
    return asked.stdout.strip().removeprefix("notAfter=") or "cannot be read"


def password() -> None:
    """Asks for the password and writes its hash, with a new signing key, to infra/.env."""
    settings()
    first = getpass.getpass("Password: ")
    if len(first) < SHORTEST:
        sys.exit(f"Too short: {SHORTEST} characters at least.")
    if first != getpass.getpass("Again: "):
        sys.exit("They differ. Nothing was changed.")
    run("uv", "sync", "--frozen", "--all-packages", "--quiet")
    # The API owns the scheme: it hashes, so the two can never disagree.
    script = "import sys; from wolf_api.auth import hash_password as h; print(h(sys.stdin.read()))"
    hashed = subprocess.run(
        (python(), "-c", script),
        input=first,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    # The API turns away every browser that came in with the last one.
    values = {"WOLF_PASSWORD_HASH": hashed, "WOLF_SECRET": secrets.token_hex(32)}
    ENV.write_text(set_env(ENV.read_text(), values))
    ENV.chmod(0o600)
    print("Set. Run `./wolf up` for it to take effect.")


def down() -> None:
    env = settings()
    service, update = names(env)
    for name in (service, f"{update}.timer"):
        subprocess.run(("systemctl", "--user", "disable", "--now", "--quiet", name), cwd=REPO)
    if not built(env):
        run(*compose(env), "down")


def size(amount: str) -> str:
    return f"{int(amount) / 2**30:.1f}G" if amount.isdigit() else "no limit"


def memory(shown: str) -> str:
    """What the deployment holds, as `systemctl show` reports it: now, at most and allowed."""
    said = read_env(shown)
    if not said.get("MemoryCurrent", "").isdigit():
        return ""
    now, peak, limit = (size(said.get(name, "")) for name in MEASURES)
    return f"memory: {now} of {limit}, {peak} at most since it started"


def measured(service: str) -> str:
    properties = [f"--property={name}" for name in MEASURES]
    asked = subprocess.run(
        ("systemctl", "--user", "show", service, *properties), capture_output=True, text=True
    )
    return asked.stdout


def status() -> None:
    env = settings()
    if name := env.get("WOLF_NAME"):
        print(f"deployment: {name}")
    api = (address(env), "/api/health")
    if not built(env):
        api = (f"http://{LOCAL}:{env['WOLF_API_PORT']}", "/health")
    for name, (url, path) in (("api", api), ("web", (address(env), "/"))):
        print(f"{name}  {'up  ' if healthy(url + path, 2) else 'down'}  {url}")
    if tls := certificate(env):
        print(f"open it at: {public(env)}")
        print(f"certificate until: {expiry(tls[0])}")
    print(f"survives a logout: {'yes' if lingers() else 'no (loginctl enable-linger)'}")
    if held := memory(measured(names(env)[0])):
        print(held)
    print(f"version: {git('describe', '--tags', '--always')}")
    print(f"looks for a release: {env.get('WOLF_AUTO_UPDATE') or 'only when told (./wolf update)'}")
    if last := last_update(env):
        print(f"last update: {told(last)}")


def told(last: dict[str, str]) -> str:
    """What the last update did, in words."""
    if last["started"] == "waits":
        return (
            f"{last['tag']} gave up waiting on {last['on']} for {last['cuts'] or 'a session'}. "
            "`./wolf update --force` cuts what still runs"
        )
    went = "moved to" if last["started"] == "yes" else "went back from"
    return f"{went} {last['tag']} on {last['on']}"


def logs(part: str) -> None:
    env = settings()
    journal = ("journalctl", "--user", "--unit", names(env)[0], "--follow", "--lines", "50")
    one = part == "api" or built(env)
    command = journal if one else (*compose(env), "logs", "--follow", "--tail", "50")
    with contextlib.suppress(KeyboardInterrupt):
        subprocess.run(command, cwd=REPO)


def main() -> None:
    parser = argparse.ArgumentParser(prog="wolf", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("up", help="start it, or restart it on the settings of infra/.env")
    commands.add_parser("down", help="stop it and keep it stopped")
    commands.add_parser("status", help="say what is up")
    commands.add_parser("password", help="set the password that opens it")
    moving = commands.add_parser("update", help="move to the latest release")
    how = moving.add_mutually_exclusive_group()
    how.add_argument("--force", action="store_true", help="even while a session is working")
    how.add_argument("--wait", action="store_true", help="once no session is working")
    how.add_argument(
        "--later", action="store_true", help="the same, without staying: from a session of it"
    )
    commands.add_parser("logs", help="follow the logs").add_argument(
        "part", nargs="?", default="api", choices=("api", "web")
    )
    args = parser.parse_args()
    try:
        if args.command == "logs":
            logs(args.part)
        elif args.command == "update":
            later() if args.later else update(args.force, args.wait)
        else:
            {"up": up, "down": down, "status": status, "password": password}[args.command]()
    except subprocess.CalledProcessError as failed:
        sys.exit(f"`{' '.join(failed.cmd)}` failed with {failed.returncode}.")


if __name__ == "__main__":
    main()
