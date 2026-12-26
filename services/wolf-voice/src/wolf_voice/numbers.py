"""Whole numbers in words, agreeing with the word they count."""

import re

# fmt: off
SPANISH = (
    "cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez",
    "once", "doce", "trece", "catorce", "quince", "dieciséis", "diecisiete", "dieciocho",
    "diecinueve", "veinte", "veintiuno", "veintidós", "veintitrés", "veinticuatro",
    "veinticinco", "veintiséis", "veintisiete", "veintiocho", "veintinueve",
)
SPANISH_TENS = (
    "treinta", "cuarenta", "cincuenta", "sesenta", "setenta", "ochenta", "noventa",
)
SPANISH_HUNDREDS = (
    "ciento", "doscientos", "trescientos", "cuatrocientos", "quinientos", "seiscientos",
    "setecientos", "ochocientos", "novecientos",
)
ENGLISH = (
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
    "nineteen",
)
ENGLISH_TENS = (
    "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety",
)
UNCOUNTED = frozenset((
    "a", "al", "coma", "con", "de", "del", "e", "en", "es", "está", "ha", "menos", "no", "o",
    "para", "por", "punto", "que", "se", "son", "va", "y", "ya",
))
# fmt: on
FEMININE = re.compile(r"(a|as|[cs]ión|[cs]iones|dad|dades)$")
MASCULINE = re.compile(r"^(día|mega|giga|tera|problema|sistema|programa|tema|esquema|idioma)s?$")


def spanish(number: int, counted: str = "") -> str:
    words = _spanish(number)
    if not counted or counted in UNCOUNTED:
        return words
    if FEMININE.search(counted) and not MASCULINE.match(counted):
        return re.sub(r"uno$", "una", words.replace("cientos", "cientas").replace("ntos", "ntas"))
    return _shortened(words)


def _shortened(words: str) -> str:
    return re.sub(r"uno$", "un", re.sub(r"veintiuno$", "veintiún", words))


def _spanish(number: int) -> str:
    if number >= 1_000_000:
        millions, rest = divmod(number, 1_000_000)
        many = "un millón" if millions == 1 else f"{_shortened(_spanish(millions))} millones"
        return _joined(many, _spanish(rest) if rest else "")
    if number >= 1000:
        thousands, rest = divmod(number, 1000)
        many = "mil" if thousands == 1 else f"{_shortened(_spanish(thousands))} mil"
        return _joined(many, _spanish(rest) if rest else "")
    if number == 100:
        return "cien"
    if number > 100:
        hundreds, rest = divmod(number, 100)
        return _joined(SPANISH_HUNDREDS[hundreds - 1], _spanish(rest) if rest else "")
    if number < len(SPANISH):
        return SPANISH[number]
    tens, rest = divmod(number, 10)
    return f"{SPANISH_TENS[tens - 3]} y {SPANISH[rest]}" if rest else SPANISH_TENS[tens - 3]


def english(number: int, _counted: str = "") -> str:
    for size, name in ((1_000_000, "million"), (1000, "thousand"), (100, "hundred")):
        if number >= size:
            many, rest = divmod(number, size)
            return _joined(f"{english(many)} {name}", english(rest) if rest else "")
    if number < len(ENGLISH):
        return ENGLISH[number]
    tens, rest = divmod(number, 10)
    return f"{ENGLISH_TENS[tens - 2]}-{ENGLISH[rest]}" if rest else ENGLISH_TENS[tens - 2]


def _joined(many: str, rest: str) -> str:
    return f"{many} {rest}".rstrip()
