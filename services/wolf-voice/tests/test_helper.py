import asyncio
import sys
from collections.abc import AsyncIterator

import pytest

from wolf_voice.fake import COMMAND, LINE
from wolf_voice.frames import BYTES_A_SECOND
from wolf_voice.helper import Helper, VoiceError

SECOND = bytes(BYTES_A_SECOND)


@pytest.fixture
async def helper() -> AsyncIterator[Helper]:
    helper = Helper(COMMAND, idle=60)
    yield helper
    await helper.close()


async def asleep(helper: Helper) -> None:
    async with asyncio.timeout(2):
        while helper.awake():  # noqa: ASYNC110
            await asyncio.sleep(0.01)


async def test_its_process_is_up_only_from_the_first_thing_asked_until_a_while_after() -> None:
    helper = Helper(COMMAND, idle=0.05)
    assert not helper.awake()
    assert await helper.ask(b"", SECOND) == b"Clean the"
    assert helper.awake()
    await asleep(helper)
    assert await helper.ask(b"", SECOND) == b"Clean the"
    await helper.close()


async def test_two_who_ask_at_once_each_get_their_own_answer(helper: Helper) -> None:
    short, long = await asyncio.gather(helper.ask(b"", SECOND), helper.ask(b"", SECOND * 30))
    assert (short, long) == (b"Clean the", LINE.encode())


async def test_one_who_leaves_halfway_does_not_garble_the_next(helper: Helper) -> None:
    leaving = asyncio.create_task(helper.ask(b"", SECOND * 30))
    await asyncio.sleep(0)
    leaving.cancel()
    assert await helper.ask(b"", SECOND) == b"Clean the"


async def test_a_process_that_dies_is_an_error_and_not_a_wait_without_end() -> None:
    helper = Helper((sys.executable, "-c", "import sys; sys.stdin.buffer.read(8)"), idle=60)
    with pytest.raises(VoiceError):
        await helper.ask(b"", SECOND)
    assert not helper.awake()
    await helper.close()
