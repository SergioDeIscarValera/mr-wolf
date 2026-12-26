"""What the agent writes, said aloud: a piece of a message in, its sound out."""

from fastapi import APIRouter, Depends, Response

from wolf_api.context import Wolf, require_login
from wolf_api.errors import ApiError
from wolf_contracts.api import Speech
from wolf_voice.helper import VoiceError

router = APIRouter(dependencies=[Depends(require_login)])


@router.post("/speech", response_class=Response)
async def speech(asked: Speech, wolf: Wolf) -> Response:
    if wolf.speaker is None:
        raise ApiError(404, "no_speech", "This machine has no model to speak with.")
    try:
        sound = await wolf.speaker.say(asked.text, asked.language)
    except VoiceError as error:
        raise ApiError(502, "speech_failed", "The process that speaks ended.") from error
    # Only figures or symbols, and nothing a person would say.
    return Response(sound, media_type="audio/wav") if sound else Response(status_code=204)
