import pytest

from wolf_voice.numbers import english, spanish
from wolf_voice.spoken import spoken


@pytest.mark.parametrize(
    ("number", "counted", "words"),
    [
        (0, "", "cero"),
        (31, "", "treinta y uno"),
        (100, "tests", "cien"),
        (154, "megas", "ciento cincuenta y cuatro"),
        (21, "tests", "veintiún"),
        (21, "líneas", "veintiuna"),
        (1, "sesión", "una"),
        (1, "problema", "un"),
        (1, "de", "uno"),
        (1, "está", "uno"),
        (200, "líneas", "doscientas"),
        (500, "pruebas", "quinientas"),
        (30, "líneas", "treinta"),
        (1000, "", "mil"),
        (21_031, "", "veintiún mil treinta y uno"),
        (1_000_001, "", "un millón uno"),
        (2_500_000, "", "dos millones quinientos mil"),
    ],
)
def test_a_number_in_spanish_agrees_with_what_it_counts(
    number: int, counted: str, words: str
) -> None:
    assert spanish(number, counted) == words


def test_a_number_in_english() -> None:
    assert english(1_250_042) == "one million two hundred fifty thousand forty-two"
    assert english(100) == "one hundred"


@pytest.mark.parametrize(
    ("written", "said"),
    [
        ("Pasan los 297 tests.", "Pasan los doscientos noventa y siete tests."),
        ("Sale la v0.23.0.", "Sale la versión cero punto veintitrés punto cero."),
        ("La versión v2, a las 9:00.", "La versión dos, a las nueve."),
        ("A las 14:35.", "A las catorce treinta y cinco."),
        ("Ocupa 640 MB en 0,3 s.", "Ocupa seiscientos cuarenta megas en cero coma tres segundos."),
        ("Baja 1 GB, un 12 %.", "Baja un giga, un doce por ciento."),
        ("Tarda poco (1.250 ms).", "Tarda poco (mil doscientos cincuenta milisegundos)."),
        ("Son 1,50 € o $20.", "Son uno coma cincuenta euros o veinte dólares."),
        ("Hace -4 °C.", "Hace menos cuatro grados."),
        ("Mire services/api/src/app.py:125.", "Mire app punto py, línea ciento veinticinco."),
        ("Está en ~/.config/ y en /etc/hosts.", "Está en config y en hosts."),
        ("Abra https://car.example.org:80/a?b=1, ya.", "Abra car punto example punto org, ya."),
        ("La PR #482, commit 142dd2e.", "La pe erre cuatrocientos ochenta y dos, commit."),
        ("Quedan 2 PRs y la API.", "Quedan dos pe erre y la API."),
        ("fetch_voice() devuelve None → nada", "fetch voice devuelve None, nada"),
        ("Hecho ✅ 🚀: `useDictation` & **más**", "Hecho: use Dictation y más"),
        ("El 2026-12-26", "El veintiséis doce dos mil veintiséis"),
        ("El 26/12/2026", "El veintiséis doce dos mil veintiséis"),
        ("Entrada/salida, git push --force", "Entrada salida, git push force"),
        ("El 007", "El cero cero siete"),
        ("El 6123456789", "El seis uno dos tres cuatro cinco seis siete ocho nueve"),
    ],
)
def test_what_is_written_in_spanish_is_said_as_a_person_would(written: str, said: str) -> None:
    assert spoken(written, "es") == said


@pytest.mark.parametrize(
    ("written", "said"),
    [
        ("Took 1,250 ms.", "Took one thousand two hundred fifty milliseconds."),
        ("Not 0.3 s.", "Not zero point three seconds."),
        ("The PR is up at 14:35.", "The P R is up at fourteen thirty-five."),
        ("See web/lib/api.ts:7 & 1 MB more", "See api dot ts, line seven and one megabyte more"),
    ],
)
def test_what_is_written_in_english_is_said_as_a_person_would(written: str, said: str) -> None:
    assert spoken(written, "en") == said


@pytest.mark.parametrize("nothing", ["", "🚀", "—", "¿?", "```", "142dd2e"])
def test_what_has_no_words_is_not_said(nothing: str) -> None:
    assert spoken(nothing, "es") == ""
