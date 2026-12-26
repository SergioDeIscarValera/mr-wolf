from array import array

from wolf_voice.reader import BLEND, SHAPES, blended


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
