from array import array
from itertools import accumulate

from wolf_voice.dictation import LONGEST, Dictation, joined, settled
from wolf_voice.frames import BYTES_A_SECOND, RATE

LOUD, QUIET = 8000, 20


def sound(seconds: float, level: int = LOUD) -> bytes:
    return array("h", [level, -level] * int(seconds * RATE / 2)).tobytes()


def test_what_was_said_is_settled_at_the_first_silence_once_there_is_enough_of_it() -> None:
    silence = sound(0.6, QUIET)
    assert settled(sound(2) + silence + sound(1)) == 0
    found = settled(sound(2) + silence + sound(3) + silence + sound(1) + silence)
    assert 5.6 < found / BYTES_A_SECOND < 6.2


def test_somebody_who_draws_no_breath_is_cut_at_the_quietest_moment() -> None:
    murmur = sound(6) + sound(0.2, LOUD // 4) + sound(3)
    assert settled(murmur) == 0
    assert 6 <= settled(murmur + sound(2)) / BYTES_A_SECOND <= 6.2


def test_a_sentence_cut_in_two_reads_as_one() -> None:
    assert joined(["Clean", "", "the car.", "and the seat.", "Then go."]) == (
        "Clean the car and the seat. Then go."
    )


async def test_a_long_dictation_is_cut_at_its_pauses_and_no_sound_is_lost_or_heard_twice() -> None:
    heard: list[bytes] = []

    async def hear(piece: bytes) -> str:
        heard.append(piece)
        return f"Piece {len(heard)}."

    dictation = Dictation(hear)
    whole = (sound(7) + sound(0.5, QUIET)) * 4 + sound(3)
    dictation.add(whole)
    text = await dictation.text()
    assert b"".join(heard) == whole
    assert max(map(len, heard)) <= LONGEST
    # It draws breath from 7 to 7.5 seconds of every 7.5.
    cuts = [end / BYTES_A_SECOND % 7.5 for end in accumulate(map(len, heard[:-1]))]
    assert len(cuts) == 4 and min(cuts) >= 7
    assert text == " ".join(f"Piece {n + 1}." for n in range(len(heard)))


async def test_only_what_is_still_open_is_heard_again() -> None:
    heard: list[int] = []

    async def hear(piece: bytes) -> str:
        heard.append(len(piece))
        return "said" if piece else ""

    dictation = Dictation(hear)
    dictation.add(sound(12))
    assert await dictation.text() == "said said"
    heard.clear()
    assert await dictation.text() == "said said"
    assert len(heard) == 1 and heard[0] < 8 * BYTES_A_SECOND + 1
