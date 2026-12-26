from array import array

import pytest

from wolf_voice.reader import BLEND, GAIN, LOUDEST, SHAPES, blended, castilian, dressed


def test_the_voice_is_one_blended_from_those_of_the_file() -> None:
    voices = max(BLEND) + 1
    style = array("f", [voice * 10 + trait for voice in range(voices) for trait in range(6)])
    pace = array("f", [float(voice) for voice in range(voices) for _ in range(2)])
    file = SHAPES.pack(voices, 2, 3, voices, 1, 2) + style.tobytes() + pace.tobytes()

    own = blended(file)

    between = sum(share * voice for voice, share in BLEND.items())
    assert SHAPES.unpack_from(own) == (1, 2, 3, 1, 1, 2)
    expected = [*(between * 10 + trait for trait in range(6)), between, between]
    assert array("f", own[SHAPES.size :]).tolist() == array("f", expected).tolist()


def test_a_sound_keeps_a_breath_around_it_and_is_raised_without_breaking() -> None:
    silence, rate = [0.001] * 500, 100
    low = dressed([*silence, 0.2, *silence], rate)
    assert len(low) == 3 + 25
    assert max(low) == 0.2 * GAIN
    assert max(dressed([*silence, 0.9, *silence], rate)) == pytest.approx(LOUDEST)
    assert dressed(silence, rate) == []


def test_every_z_of_spain_is_written_as_the_model_keeps_to_it() -> None:
    assert castilian("Cinco casas, quizá luz") == "θzinco casas, quiθθhá luθθh"
