from wolf_voice.phrases import LONGEST, Phrases


def written(text: str, by: int = 3) -> list[str]:
    phrases = Phrases()
    pieces = [one for at in range(0, len(text), by) for one in phrases.add(text[at : at + by])]
    return pieces + phrases.rest()


def test_the_first_piece_ends_at_the_first_breath_and_the_rest_at_a_full_stop() -> None:
    assert written("Un momento, lo miro. Hay tres sesiones, y una trabaja. ¿Sigo?") == [
        "Un momento,",
        "lo miro.",
        "Hay tres sesiones, y una trabaja.",
        "¿Sigo?",
    ]


def test_a_figure_is_not_cut_in_two() -> None:
    assert written("Quedan 4.6 GB libres a las 14:35, señor.") == [
        "Quedan 4.6 GB libres a las 14:35,",
        "señor.",
    ]


def test_a_sentence_without_end_is_said_before_it_ends() -> None:
    pieces = written("Hecho. " + "y otra cosa más, " * 20)
    assert len(pieces) > 2
    assert max(map(len, pieces)) <= LONGEST + 20


def test_after_a_silence_it_opens_again() -> None:
    phrases = Phrases()
    phrases.add("Voy a mirarlo. Ahora")
    assert phrases.rest() == ["Ahora"]
    assert phrases.add("Pues bien, son tres") == ["Pues bien,"]
