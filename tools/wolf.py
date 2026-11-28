#!/usr/bin/env python3
"""Start, stop and watch a deployment: the API as a service of this user, the web beside it."""

from __future__ import annotations

import argparse
import contextlib
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ENV = REPO / "infra" / ".env"
SERVICE = "wolf-api.service"
COMPOSE = ("docker", "compose", "--env-file", str(ENV), "-f", str(REPO / "infra" / "compose.yaml"))
PORTS = ("WOLF_WEB_PORT", "WOLF_API_PORT")
WEB = REPO / "apps" / "wolf-web"
# Where the web runs: in a container behind nginx, or built here and served by the API.
MODES = ("container", "built")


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
    return found


def unit(repo: Path, path: str, built: bool = False) -> str:
    """The systemd unit of the API. A `%` is systemd's own, so a real one is doubled.

    With the web built here, the API serves it too, on the port of the web.
    """
    here = str(repo).replace("%", "%%")
    port = "${WOLF_WEB_PORT}" if built else "${WOLF_API_PORT}"
    serve = f"--factory wolf_api.main:app --host 127.0.0.1 --port {port}"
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
{dist}ExecStart="{here}/.venv/bin/uvicorn" {serve}
Restart=on-failure

[Install]
WantedBy=default.target
"""


def run(*command: str, cwd: Path = REPO) -> None:
    subprocess.run(command, check=True, cwd=cwd)


def built(env: dict[str, str]) -> bool:
    return env.get("WOLF_WEB") == "built"


def healthy(url: str, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:  # noqa: S310 -- built here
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


def up() -> None:
    env = settings()
    run("uv", "sync", "--frozen", "--all-packages")
    if built(env):
        run("pnpm", "install", "--frozen-lockfile", cwd=WEB)
        run("pnpm", "build", cwd=WEB)
    target = Path.home() / ".config" / "systemd" / "user" / SERVICE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(unit(REPO, os.environ["PATH"], built(env)))
    run("systemctl", "--user", "daemon-reload")
    run("systemctl", "--user", "enable", "--quiet", SERVICE)
    run("systemctl", "--user", "restart", SERVICE)
    if not built(env):
        run(*COMPOSE, "up", "--detach", "--build", "--quiet-pull")
    web = f"http://127.0.0.1:{env['WOLF_WEB_PORT']}"
    if not healthy(f"{web}/api/health", 60):
        sys.exit("It did not answer in a minute. Look at `./wolf status` and `./wolf logs`.")
    print(f"Mr. Wolf is at {web}")
    if not lingers():
        print("It stops when this user logs out. To keep it up: loginctl enable-linger")


def down() -> None:
    env = settings()
    subprocess.run(("systemctl", "--user", "disable", "--now", "--quiet", SERVICE), cwd=REPO)
    if not built(env):
        run(*COMPOSE, "down")


def status() -> None:
    env = settings()
    api = (
        ("api", "WOLF_WEB_PORT", "/api/health")
        if built(env)
        else ("api", "WOLF_API_PORT", "/health")
    )
    for name, port, path in (api, ("web", "WOLF_WEB_PORT", "/")):
        url = f"http://127.0.0.1:{env[port]}"
        print(f"{name}  {'up  ' if healthy(url + path, 2) else 'down'}  {url}")
    print(f"survives a logout: {'yes' if lingers() else 'no (loginctl enable-linger)'}")


def logs(part: str) -> None:
    journal = ("journalctl", "--user", "--unit", SERVICE, "--follow", "--lines", "50")
    one = part == "api" or built(settings())
    command = journal if one else (*COMPOSE, "logs", "--follow", "--tail", "50")
    with contextlib.suppress(KeyboardInterrupt):
        subprocess.run(command, cwd=REPO)


def main() -> None:
    parser = argparse.ArgumentParser(prog="wolf", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("up", help="start it, or restart it on the settings of infra/.env")
    commands.add_parser("down", help="stop it and keep it stopped")
    commands.add_parser("status", help="say what is up")
    commands.add_parser("logs", help="follow the logs").add_argument(
        "part", nargs="?", default="api", choices=("api", "web")
    )
    args = parser.parse_args()
    try:
        if args.command == "logs":
            logs(args.part)
        else:
            {"up": up, "down": down, "status": status}[args.command]()
    except subprocess.CalledProcessError as failed:
        sys.exit(f"`{' '.join(failed.cmd)}` failed with {failed.returncode}.")


if __name__ == "__main__":
    main()
