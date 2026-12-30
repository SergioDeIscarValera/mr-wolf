"""Somebody calls a project, or Mr. Wolf himself: their voice comes in as bytes, 16-bit samples of
one channel at 16 kHz, and his goes out as `CallOutput` frames and the sound of each piece."""

from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Query, Response, WebSocket

from wolf_agent.engine import CallSpec, EngineError
from wolf_agent.persona import CALLER
from wolf_api.calls.call import Call
from wolf_api.calls.desk import SessionsDesk
from wolf_api.calls.greetings import GREETINGS, offered, recorded
from wolf_api.calls.line import Line
from wolf_api.context import Context, Me, Wolf, require_login, require_project
from wolf_api.dictation import NO_VOICE, VOICE_FAILED, expected
from wolf_api.errors import ApiError
from wolf_api.sessions import projects
from wolf_contracts.api import Greeting, Language
from wolf_contracts.engine import Effort
from wolf_voice.helper import VoiceError

router = APIRouter(dependencies=[Depends(require_login)])
NO_PROJECT, OVER = 4405, 4410
# Whoever answers a call must be quick: what takes thought is done by the sessions he starts.
MODEL = "haiku"
EFFORT: Effort = "low"
TONGUES: dict[Language, str] = {
    "en": "English",
    "es": "Spanish of Spain, with usted and no “señor”, where your name is el señor Lobo",
}
PLACE = (
    "\n# This call\n\nSpeak {tongue}, whatever language a tool answers in.\n{who}{about}\n"
    "Say each figure and each name as it is said in that language.\n"
    "You have picked up already, with these words: “{greeting}”\n"
)
WHO = "The caller is {who}. You know them, and say their name once in the call at most.\n"
ABOUT = (
    "The caller calls the project {project}. What they ask is about it unless they name another."
)
GENERAL = "The caller calls you, not one project: ask which one when it matters and is not clear."


def _instructions(project: str | None, language: Language, greeting: str, who: str) -> str:
    return CALLER + PLACE.format(
        tongue=TONGUES[language],
        who=WHO.format(who=who) if who else "",
        about=GENERAL if project is None else ABOUT.format(project=project),
        greeting=greeting,
    )


async def _place(
    wolf: Context, person: str, project: str | None, language: Language, greeting: str
) -> Call:
    voice, speaker, exchange = wolf.voice, wolf.speaker, wolf.exchange
    assert voice and speaker and exchange
    words = expected(wolf, person)
    line = Line(uuid4().hex)
    desk = SessionsDesk(wolf, line, person, project)
    known = projects(wolf.settings)
    if project is not None and project not in known:
        raise ApiError(404, "project_not_found", f"No project {project}.")
    directory = wolf.workspaces.make() if project is None else known[project]
    listener = exchange.listener()
    introductions = wolf.registry.introductions
    _, who = introductions.whole(person, project) if introductions else ("", "")

    async def clear() -> None:
        await listener.close()
        if project is None:
            await wolf.workspaces.erase(directory)

    try:
        mind = await wolf.engine.call(
            CallSpec(
                cwd=directory,
                instructions=_instructions(project, language, greeting, who),
                tools=desk.tools(),
                reads=tuple(desk.reached().values()),
                model=MODEL,
                effort=EFFORT,
            )
        )
    except EngineError:
        await clear()
        raise

    async def after() -> None:
        await mind.close()
        await clear()

    async def hear(sound: bytes) -> str:
        return await voice.hear(sound, words)

    async def say(text: str) -> bytes:
        return await wolf.recordings.say(text, language, speaker)

    call = Call(line, mind, desk, hear, say, listener, language, greeting)
    await exchange.start(person, call, after)
    return call


@router.get("/call/greetings")
async def greetings(language: Language) -> list[Greeting]:
    return offered(language)


@router.get("/call/greetings/{name}", response_class=Response)
async def greeting(name: str, wolf: Wolf) -> Response:
    if wolf.speaker is None:
        raise ApiError(404, "no_speech", "This machine has no model to speak with.")
    if name not in GREETINGS:
        raise ApiError(404, "greeting_not_found", f"No greeting {name}.")
    try:
        sound = await recorded(name, wolf.recordings, wolf.speaker)
    except VoiceError as error:
        raise ApiError(502, "speech_failed", "The process that speaks ended.") from error
    return Response(
        sound,
        media_type="audio/wav",
        headers={"cache-control": "private, max-age=31536000, immutable"},
    )


@router.websocket("/call")
async def call(
    socket: WebSocket,
    me: Me,
    wolf: Wolf,
    project: str | None = None,
    language: Language = "en",
    greeting: Annotated[str, Query(description="The id of what the page picks up with.")] = "",
    held: Annotated[str, Query(description="The id of a call whose link dropped.")] = "",
) -> None:
    await socket.accept()
    exchange = wolf.exchange
    if wolf.voice is None or wolf.speaker is None or exchange is None:
        await socket.close(NO_VOICE, "no_voice")
        return
    try:
        if project is not None:
            require_project(wolf, me, project)
        _, picked_up = GREETINGS.get(greeting, (language, ""))
        one = (
            exchange.held(me, held)
            if held
            else await _place(wolf, me, project, language, picked_up)
        )
    except ApiError:
        await socket.close(NO_PROJECT, "project_not_found")
        return
    except EngineError:
        await socket.close(VOICE_FAILED, "engine_failed")
        return
    if one is None:
        await socket.close(OVER, "call_over")
        return
    await one.line.carry(socket, one.take, one.told)
