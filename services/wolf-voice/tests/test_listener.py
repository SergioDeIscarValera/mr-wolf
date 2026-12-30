from wolf_voice.fake import NOTICES
from wolf_voice.listener import Listener


async def test_it_tells_a_voice_from_a_silence() -> None:
    listener = Listener(NOTICES)
    assert [await listener.notices(sound) for sound in (bytes(4), b"\1\0", bytes(4))] == [
        False,
        True,
        False,
    ]
    await listener.close()
