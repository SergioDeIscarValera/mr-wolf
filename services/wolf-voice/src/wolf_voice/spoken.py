"""What is written, as somebody would say it: a model reads words well, and little else."""

import re
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from wolf_voice.numbers import english, spanish

ADDRESS = re.compile(r"https?://(?:www\.)?([^\s/:?#]+)[^\s]*?(?=[.,;:!?)]*(?:\s|$))")
PATH = re.compile(r"(?<![\w/])(?:(?:~|\.{1,2})?/(?:[\w.@-]+/)*|(?:[\w.@-]+/)+)[\w.@-]*\w/?")
LINE = re.compile(r"(\.\w+):(\d+)(?::\d+)?")
HASH = re.compile(r"\b(?=[a-f]*\d)(?=\d*[a-f])[0-9a-f]{7,40}\b")
DATE = re.compile(r"\b(\d{4})-(\d\d)-(\d\d)\b")
TIME = re.compile(r"\b(\d{1,2}):(\d\d)(?::\d\d)?\b")
PRICE = re.compile(r"([$€£])\s?(\d+(?:[.,]\d+)*)")
NUMBER = re.compile(r"(?:(?<![\w)])[-\u2212])?\d+(?:[.,]\d+)*")
MINUS = "-\u2212"
WORD = re.compile(r"\s*([^\W\d_]+)")
HUMP = re.compile(r"(?<=[a-z]{2})(?=[A-Z])")
INITIALS = re.compile(r"\b([B-DF-HJ-NP-TV-Z]{2,5})s?\b")
INNER_DOT = re.compile(r"(?<=\w)\.(?=\w)")
ARROW = re.compile(r"\s*[→⇒➜]\s*")
MARKS = re.compile(r"\(\)|--+|[_`*#~|<>{}\[\]\\^=+/]")
LOOSE = re.compile(r"\s+(?=[.,;:!?)»”])|(?<=[(¿¡«“])\s+")
# Past this, a number is a name: nobody says it as an amount.
LONGEST = 9
SPEAKABLE = "LMNPZ"

# fmt: off
SPANISH_LETTERS = {
    "B": "be",
    "C": "ce",
    "D": "de",
    "F": "efe",
    "G": "ge",
    "H": "hache",
    "J": "jota",
    "K": "ka",
    "L": "ele",
    "M": "eme",
    "N": "ene",
    "P": "pe",
    "Q": "cu",
    "R": "erre",
    "S": "ese",
    "T": "te",
    "V": "uve",
    "W": "uve doble",
    "X": "equis",
    "Y": "i griega",
    "Z": "zeta",
}
# fmt: on


@dataclass(frozen=True)
class Tongue:
    number: Callable[[int, str], str]
    # What parts the thousands of a number.
    group: str
    point: str
    dot: str
    minus: str
    line: str
    version: str
    ampersand: str
    # What a unit is called, for one and for many.
    units: Mapping[str, tuple[str, str]]
    letters: Mapping[str, str]


TONGUES = {
    "es": Tongue(
        number=spanish,
        group=".",
        point="coma",
        dot="punto",
        minus="menos",
        line="línea",
        version="versión",
        ampersand="y",
        units={
            "KB": ("kilobyte", "kilobytes"),
            "MB": ("mega", "megas"),
            "GB": ("giga", "gigas"),
            "TB": ("tera", "teras"),
            "ms": ("milisegundo", "milisegundos"),
            "s": ("segundo", "segundos"),
            "min": ("minuto", "minutos"),
            "h": ("hora", "horas"),
            "Hz": ("hercio", "hercios"),
            "GHz": ("gigahercio", "gigahercios"),
            "px": ("píxel", "píxeles"),
            "km": ("kilómetro", "kilómetros"),
            "kg": ("kilo", "kilos"),
            "°C": ("grado", "grados"),
            "ºC": ("grado", "grados"),
            "%": ("por ciento", "por ciento"),
            "€": ("euro", "euros"),
            "$": ("dólar", "dólares"),
            "£": ("libra", "libras"),
        },
        letters=SPANISH_LETTERS,
    ),
    "en": Tongue(
        number=english,
        group=",",
        point="point",
        dot="dot",
        minus="minus",
        line="line",
        version="version",
        ampersand="and",
        units={
            "KB": ("kilobyte", "kilobytes"),
            "MB": ("megabyte", "megabytes"),
            "GB": ("gigabyte", "gigabytes"),
            "TB": ("terabyte", "terabytes"),
            "ms": ("millisecond", "milliseconds"),
            "s": ("second", "seconds"),
            "min": ("minute", "minutes"),
            "h": ("hour", "hours"),
            "Hz": ("hertz", "hertz"),
            "GHz": ("gigahertz", "gigahertz"),
            "px": ("pixel", "pixels"),
            "km": ("kilometre", "kilometres"),
            "kg": ("kilo", "kilos"),
            "°C": ("degree", "degrees"),
            "ºC": ("degree", "degrees"),
            "%": ("percent", "percent"),
            "€": ("euro", "euros"),
            "$": ("dollar", "dollars"),
            "£": ("pound", "pounds"),
        },
        letters={},
    ),
}


def spoken(text: str, language: str) -> str:
    """The words of the text, or nothing when it has none."""
    tongue = TONGUES[language]
    text = unicodedata.normalize("NFC", text)
    text = ADDRESS.sub(r"\1", text)
    text = PATH.sub(lambda path: _end(path[0]), text)
    text = LINE.sub(rf"\1, {tongue.line} \2", text)
    text = HASH.sub("", text)
    text = re.sub(rf"(?:\b{tongue.version}\s+)?\bv(?=\d)", f"{tongue.version} ", text)
    text = DATE.sub(r"\3 \2 \1", text)
    text = TIME.sub(lambda time: time[1] if time[2] == "00" else f"{time[1]} {time[2]}", text)
    text = PRICE.sub(r"\2 \1", text)
    text = _units(tongue).sub(lambda amount: _measured(amount, tongue), text)
    text = NUMBER.sub(lambda number: _counted(number, tongue), text)
    text = HUMP.sub(" ", text)
    text = INITIALS.sub(lambda name: _spelled(name[1], tongue), text)
    text = INNER_DOT.sub(f" {tongue.dot} ", text)
    text = ARROW.sub(", ", text).replace("&", f" {tongue.ampersand} ")
    text = MARKS.sub(" ", text)
    text = "".join(letter for letter in text if unicodedata.category(letter)[0] in SPEAKABLE)
    text = LOOSE.sub("", " ".join(text.split()))
    return text if any(letter.isalpha() for letter in text) else ""


def _end(path: str) -> str:
    """Of a path, only what it leads to; of words with a bar between them, all of them."""
    rooted = path[0] in "~./"
    if any(letter.isalpha() for letter in path) and (rooted or path.count("/") > 1):
        return path.rstrip("/").rpartition("/")[2].lstrip(".")
    return path.replace("/", " ")


def _units(tongue: Tongue) -> re.Pattern[str]:
    names = "|".join(sorted(map(re.escape, tongue.units), key=len, reverse=True))
    return re.compile(rf"(\d+(?:[.,]\d+)*)\s?({names})(?!\w)")


def _measured(amount: re.Match[str], tongue: Tongue) -> str:
    one, many = tongue.units[amount[2]]
    return f"{amount[1]} {one if amount[1] == '1' else many}"


def _counted(number: re.Match[str], tongue: Tongue) -> str:
    written = number[0].lstrip(MINUS)
    sign = f"{tongue.minus} " if written != number[0] else ""
    if re.fullmatch(rf"[1-9]\d{{0,2}}(\{tongue.group}\d{{3}})+", written):
        written = written.replace(tongue.group, "")
    whole, *rest = re.split(r"[.,]", written)
    if not rest:
        after = WORD.match(number.string, number.end())
        return f" {sign}{_amount(whole, after[1].lower() if after else '', tongue)} "
    between = tongue.point if len(rest) == 1 else tongue.dot
    return f" {sign}{f' {between} '.join(_amount(part, '', tongue) for part in (whole, *rest))} "


def _amount(digits: str, counted: str, tongue: Tongue) -> str:
    if len(digits) > LONGEST or (digits[0] == "0" and len(digits) > 1):
        return " ".join(tongue.number(int(digit), "") for digit in digits)
    return tongue.number(int(digits), counted)


def _spelled(initials: str, tongue: Tongue) -> str:
    return " ".join(tongue.letters.get(letter, letter) for letter in initials)
