import pytest

from wolf_voice.turns import ASKED, OPEN, SAID, breaks_in, meant, patience

SAYING = "He revisado los registros y el fallo está en la conexión con la base de datos."


@pytest.mark.parametrize(
    "heard",
    [
        "Espera.",
        "No, eso no.",
        "Para",
        "Vale, pero mira antes",
        "Oye, Lobo",
        "Sí, sí, espera",
        "¿Y cuánto tarda eso",
        "Wait",
        "Okay but what about the tests",
    ],
)
def test_whoever_breaks_in_is_let_in_before_they_are_done(heard: str) -> None:
    assert breaks_in(heard, SAYING, done=False)


@pytest.mark.parametrize(
    "heard",
    ["Vale.", "Sí, sí.", "Ajá.", "Ya veo.", "Muy bien, perfecto.", "Uh huh.", "Got it.", ""],
)
def test_a_passing_remark_never_stops_the_other(heard: str) -> None:
    assert breaks_in(heard, SAYING, done=False) is None
    assert breaks_in(heard, SAYING, done=True) is False


def test_a_word_or_two_wait_for_the_person_to_be_done() -> None:
    assert breaks_in("¿Cuál?", SAYING, done=False) is None
    assert breaks_in("¿Cuál?", SAYING, done=True)


def test_an_assent_answers_a_question() -> None:
    asking = "¿Lo lanzo esta noche?"
    assert breaks_in("Sí.", asking, done=True, asked=True)
    assert not breaks_in("Sí.", asking, done=True)


@pytest.mark.parametrize("heard", ["El fallo está en la conexión.", "revisado los registros y él"])
def test_what_the_microphone_hears_of_the_other_voice_is_nobody(heard: str) -> None:
    assert breaks_in(heard, SAYING, done=False) is None
    assert breaks_in(heard, SAYING, done=True) is False


@pytest.mark.parametrize(
    ("heard", "wait"),
    [
        ("¿Cómo va el despliegue?", ASKED),
        ("Lanza una sesión en el proyecto.", SAID),
        ("Quiero que mires el.", OPEN),
        ("Lo que pasa es que.", OPEN),
        ("Sí, pero", OPEN),
        ("Look at the", OPEN),
    ],
)
def test_a_sentence_left_open_is_given_longer(heard: str, wait: float) -> None:
    assert patience(heard) == wait


@pytest.mark.parametrize(
    ("heard", "said"),
    [
        ("C", "Sí"),
        ("Si", "Sí"),
        ("See Adelante.", "Sí Adelante."),
        ("Sig adelante.", "Sí adelante."),
        ("Sí, adelante.", "Sí, adelante."),
        ("Se ha caído.", "Se ha caído."),
        ("Si puedes, lánzala.", "Si puedes, lánzala."),
        ("Cierra.", "Cierra."),
        ("No.", "No."),
    ],
)
def test_a_short_yes_is_taken_for_one_however_it_was_heard(heard: str, said: str) -> None:
    assert meant(heard, "es") == said
    assert meant(heard, "en") == heard
