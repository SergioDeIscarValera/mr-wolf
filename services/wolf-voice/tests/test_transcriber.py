import asyncio
import sys
from collections.abc import AsyncIterator

import pytest

from wolf_voice.fake import COMMAND, LINE
from wolf_voice.frames import BYTES_A_SECOND
from wolf_voice.transcriber import Transcriber, VoiceError

SECOND = bytes(BYTES_A_SECOND)


@pytest.fixture
async def voice() -> AsyncIterator[Transcriber]:
    transcriber = Transcriber(COMMAND)
    yield transcriber
    await transcriber.close()


async def asleep(voice: Transcriber) -> None:
    async with asyncio.timeout(2):
        while voice.awake():  # noqa: ASYNC110
            await asyncio.sleep(0.01)


async def test_its_process_is_up_only_from_the_first_sound_until_a_while_after() -> None:
    voice = Transcriber(COMMAND, idle=0.05)
    assert not voice.awake()
    assert await voice.hear(SECOND) == "Clean the"
    assert voice.awake()
    await asleep(voice)
    assert await voice.hear(SECOND) == "Clean the"
    await voice.close()


async def test_two_who_speak_at_once_each_get_their_own_text(voice: Transcriber) -> None:
    short, long = await asyncio.gather(voice.hear(SECOND), voice.hear(SECOND * 30))
    assert (short, long) == ("Clean the", LINE)


async def test_one_who_leaves_halfway_does_not_garble_the_next(voice: Transcriber) -> None:
    leaving = asyncio.create_task(voice.hear(SECOND * 30))
    await asyncio.sleep(0)
    leaving.cancel()
    assert await voice.hear(SECOND) == "Clean the"


async def test_a_process_that_dies_is_an_error_and_not_a_wait_without_end() -> None:
    voice = Transcriber((sys.executable, "-c", "import sys; sys.stdin.buffer.read(8)"))
    with pytest.raises(VoiceError):
        await voice.hear(SECOND)
    assert not voice.awake()
    await voice.close()
