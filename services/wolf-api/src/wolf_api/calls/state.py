"""How the server, a project and its sessions are now, in the words of a note to an agent."""

import time
from collections.abc import Iterable
from datetime import datetime

from wolf_api.context import Context
from wolf_api.push.herald import shortened
from wolf_api.sessions import LiveSession
from wolf_contracts.api import Frame, MachineReading
from wolf_contracts.engine import Prompt, Text, ToolCall

GIGABYTE = 1024**3
# How far back in a transcript its last words are looked for, in frames.
BACK = 80
# As much of what a session said as a call has use for, from its end, where the outcome is.
LONGEST = 1500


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
