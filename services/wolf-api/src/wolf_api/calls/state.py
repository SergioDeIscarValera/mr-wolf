"""How the server, a project and its sessions are now, in the words of a note to an agent."""

import asyncio
import json
import time
from asyncio.subprocess import DEVNULL, PIPE, STDOUT
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

from wolf_api.context import Context
from wolf_api.push.herald import shortened
from wolf_api.sessions import LiveSession
from wolf_contracts.api import Frame, MachineReading
from wolf_contracts.engine import Prompt, Text, ToolCall

GIGABYTE = 1024**3
# How long, in seconds, a command that only looks may take.
PATIENCE = 5
# How far back in a transcript its last words are looked for, in frames.
BACK = 80
# As much of what a session said as a call has use for, from its end, where the outcome is.
LONGEST = 1500
UNITS = Path(".config/systemd/user")
COMMITS = 8
# As much of a change as a call has use for, from its start, where the files are named.
SHOWN = 6000
LINES = 40
# As many files as tell what a project is, and as much of what it says of itself, in characters.
FILES, OPENING = 40, 800
LAST = "last"
# What a voice must never say.
SECRETS = [f":(exclude,glob)**/{name}" for name in (".env*", "*.pem", "*.key")]


async def _printed(*command: str, stderr: int = DEVNULL) -> str:
    """What a command that changes nothing prints. Nothing where it is missing, fails or hangs."""
    try:
        process = await asyncio.create_subprocess_exec(*command, stdout=PIPE, stderr=stderr)
    except OSError:
        return ""
    try:
        async with asyncio.timeout(PATIENCE):
            printed, _ = await process.communicate()
    except TimeoutError:
        process.kill()
        await process.wait()
        return ""
    return printed.decode(errors="replace").strip() if process.returncode == 0 else ""


def machine(reading: MachineReading) -> str:
    memory = reading.memory
    used, total = (memory.total - memory.available) / GIGABYTE, memory.total / GIGABYTE
    parts = [f"processor {reading.cpu.used:.0%}", f"memory {used:.1f} of {total:.0f} GB used"]
    if reading.cpu.temperature:
        parts.append(f"{reading.cpu.temperature:.0f} degrees")
    fullest = max((disk.used / disk.total for disk in reading.disks if disk.total), default=0)
    parts += [f"disk {fullest:.0%} full", f"up {reading.uptime // 86400:.0f} days"]
    return f"Server: {', '.join(parts)}."


def named(session: LiveSession) -> str:
    place = f"in {session.project}" if session.project else "a temporary chat"
    return f"“{session.title or 'untitled'}” {place}"


def doing(session: LiveSession) -> str:
    if session.info.waiting:
        return "waits for an answer of the person"
    if session.working:
        return "at work"
    return "at rest, with work left running" if session.background else "at rest"


def sessions(seen: Iterable[LiveSession]) -> str:
    busy = [f"{named(one)} {doing(one)}" for one in seen if doing(one) != "at rest"]
    return f"Sessions: {'; '.join(busy)}." if busy else "Every session is at rest."


async def now(wolf: Context, seen: Iterable[LiveSession]) -> str:
    with wolf.machine.watch() as readings:
        reading = await readings.get()
    usage = wolf.engine.guard.last
    windows = usage.windows.items() if usage else ()
    spent = ", ".join(f"{name.replace('_', ' ')} {window.used:.0%}" for name, window in windows)
    parts = [
        f"{datetime.now():%A %Y-%m-%d %H:%M}.",
        machine(reading),
        f"Account usage: {spent}." if spent else "",
        sessions(seen),
    ]
    return " ".join(filter(None, parts))


async def services() -> str:
    """The services the owner of the machine put on it, the ones that failed, and the containers:
    not the dozens any desktop runs."""
    own = sorted(path.name for path in (Path.home() / UNITS).glob("*.service"))
    listing = ("list-units", "--type=service", "--all", "--output=json")
    mine, system, containers = await asyncio.gather(
        _printed("systemctl", "--user", *listing),
        _printed("systemctl", *listing, "--failed"),
        _printed("docker", "ps", "--all", "--format", "{{.Names}}: {{.Status}}"),
    )
    units = json.loads(mine or "[]")
    lines = [
        f"{unit['unit']}: {unit['active']}, {unit['sub']}"
        for unit in units
        if unit["unit"] in own or unit["active"] == "failed"
    ]
    lines += [f"{unit['unit']}: failed" for unit in json.loads(system or "[]")]
    return "\n".join([*lines, *containers.splitlines()]) or "I find no service of theirs."


async def written(service: str) -> str:
    """The last lines a service or a container wrote."""
    journal = ("journalctl", "--quiet", "--no-pager", "--output=cat", f"--lines={LINES}")
    logs = await asyncio.gather(
        _printed(*journal, f"--user-unit={service}"),
        _printed(*journal, f"--unit={service}"),
        _printed("docker", "logs", f"--tail={LINES}", "--", service, stderr=STDOUT),
    )
    return next(filter(None, logs), "")[-SHOWN:] or f"{service} wrote nothing I can read."


def _git(directory: Path) -> tuple[str, ...]:
    return ("git", "-C", str(directory), "--no-optional-locks")


async def changes(directory: Path, commit: str) -> str:
    """What a commit changed, found by its message or the last one, or what is not committed."""
    git, how = _git(directory), ("--no-ext-diff", "--no-textconv", "--stat", "--patch")
    if commit:
        wanted = [] if commit == LAST else ["--fixed-strings", "-i", f"--grep={commit}"]
        log = ("log", "-1", "--format=%ar, %an: %s", "--diff-merges=first-parent", *wanted)
        found = await _printed(*git, *log, *how, "--", ".", *SECRETS)
        return found[:SHOWN] or f"No commit says {commit}."
    diff, status = await asyncio.gather(
        _printed(*git, "diff", "HEAD", *how, "--", ".", *SECRETS),
        _printed(*git, "status", "--short"),
    )
    return f"{status}\n{diff}"[:SHOWN] if status else "Everything is committed."


def _contents(directory: Path) -> str:
    """What is at the top of a directory, and how it introduces itself."""
    found = sorted(directory.iterdir())
    names = ", ".join(one.name for one in found[:FILES] if one.name[0] != ".") or "none"
    told = f"Its files are in {directory}: {names}."
    for one in found:
        if one.stem.lower() == "readme" and one.is_file():
            with one.open(encoding="utf-8", errors="replace") as readme:
                return f"{told}\n{one.name} opens so:\n{readme.read(OPENING)}\n"
    return told


async def project(directory: Path) -> str:
    git, place = _git(directory), await asyncio.to_thread(_contents, directory)
    branch, changes, commits = await asyncio.gather(
        _printed(*git, "branch", "--show-current"),
        _printed(*git, "status", "--short"),
        _printed(*git, "log", f"-{COMMITS}", "--format=%ar, %an: %s"),
    )
    if not commits:
        return f"{place} It has no commit."
    changed = len(changes.splitlines())
    return (
        f"{place} Branch {branch or 'none'}, {changed} files changed and not committed.\n{commits}"
    )


async def last_said(session: LiveSession) -> str:
    """What a session was last asked, what it said since, and what it does now."""
    model = session.spec.model or "that is the default"
    works = f"It works with the model {model} at {session.spec.effort} effort."
    if not session.said:
        return f"{works} It has said nothing yet."
    frames = [
        Frame.model_validate_json(line)
        for line in await anext(session.batches(max(0, session.said - BACK)))
    ]
    asked = said = tool = ""
    for frame in frames:
        match frame.event:
            case Prompt(text=text):
                asked, said, tool = text, "", ""
            case Text(text=text, parent=None):
                said, tool = text, ""
            case ToolCall(tool=used, parent=None):
                tool = used
    minutes = (time.time() - session.active_at) // 60
    parts = [
        f"{named(session)} is {doing(session)}, last active {minutes:.0f} minutes ago.",
        works,
        f"It was asked: {shortened(asked)}" if asked else "",
        f"It last said: {said[-LONGEST:]}" if said else "",
        f"It is using {tool}." if tool and session.working else "",
    ]
    return "\n".join(filter(None, parts))
