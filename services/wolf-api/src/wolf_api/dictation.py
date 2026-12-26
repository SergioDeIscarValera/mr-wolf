"""What a person says to the page: their voice coming in as bytes, its text going out.

The voice is 16-bit samples of one channel at 16 kHz. A text frame, whatever it holds, says that
the person is done: the last `Transcript` follows, and the end.
"""

import asyncio
import contextlib

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from wolf_api.context import Me, Wolf, require_login
from wolf_api.sessions import projects
from wolf_contracts.api import Transcript
from wolf_voice.dictation import Dictation
from wolf_voice.transcriber import VoiceError

router = APIRouter(dependencies=[Depends(require_login)])
NO_VOICE = 4404
VOICE_FAILED = 4500
# How often what was said is heard again while the person speaks, and for how many times what
# that took the processor is then left alone.
BEAT = 0.25
REST = 4
# What people say to an agent that no dictionary of their language has.
# fmt: off
TRADE = (
    "API", "backend", "branch", "build", "bug", "commit", "CPU", "CSS", "deploy", "develop",
    "Docker", "endpoint", "feature", "FastAPI", "fix", "framework", "frontend", "Git", "GitHub",
    "hotfix", "HTML", "issue", "JavaScript", "JSON", "Linux", "log", "main", "merge", "Node", "npm",
    "pipeline", "prompt", "pull request", "push", "Python", "RAM", "React", "rebase", "release",
    "script", "SQL", "token", "TypeScript", "websocket", "worktree", "Lobo", "Wolf",
)
# fmt: on


async def _take(socket: WebSocket, speech: Dictation) -> bool:
    """Whether the person got to the end, and did not just leave."""
    while (message := await socket.receive())["type"] != "websocket.disconnect":
        if (sound := message.get("bytes")) is None:
            return True
        speech.add(sound)
    return False


async def _tell(socket: WebSocket, speech: Dictation, taking: asyncio.Task[bool]) -> None:
    said, wait = "", BEAT
    now = asyncio.get_running_loop().time
    while not (await asyncio.wait({taking}, timeout=wait))[0]:
        if not speech.fresh:
            continue
        started = now()
        text = await speech.text()
        wait = max(BEAT, REST * (now() - started))
        if text != said:
            said = text
            await socket.send_text(Transcript(text=text).model_dump_json())
    if taking.result():
        await socket.send_text(Transcript(text=await speech.text(), done=True).model_dump_json())
        await socket.close()


@router.websocket("/dictation")
async def dictation(socket: WebSocket, me: Me, wolf: Wolf) -> None:
    await socket.accept()
    if (voice := wolf.voice) is None:
        await socket.close(NO_VOICE, "no_voice")
        return
    known = (name for name in projects(wolf.settings) if wolf.sharing.reaches(me, name))
    words = [*TRADE, *(name.replace("-", " ") for name in known)]
    speech = Dictation(lambda sound: voice.hear(sound, words))
    taking = asyncio.create_task(_take(socket, speech))
    try:
        # The person may be gone by the time there is something to tell.
        with contextlib.suppress(WebSocketDisconnect, RuntimeError):
            # Up before the pace is set: the time it takes to start is not what hearing takes.
            await voice.hear(b"")
            await _tell(socket, speech, taking)
    except VoiceError:
        await socket.close(VOICE_FAILED, "voice_failed")
    finally:
        taking.cancel()
