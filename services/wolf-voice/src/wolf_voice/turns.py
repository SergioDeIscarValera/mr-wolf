"""Whose turn it is in a conversation, told by the words: when somebody breaks in, and when they are
done."""

import re
import unicodedata
from difflib import SequenceMatcher

# What people say for the other to go on.
ASSENT = (
    "a ver", "ah", "aha", "aja", "bien", "bueno", "claro", "correcto", "de acuerdo", "eh",
    "entendido", "entiendo", "eso es", "exacto", "genial", "guay", "hm", "hmm", "mhm", "mm", "mmm",
    "muy bien", "ok", "okay", "perfecto", "por supuesto", "si", "uh", "um", "vale", "venga", "ya",
    "ya veo",
    "alright", "cool", "exactly", "fine", "good", "got it", "great", "huh", "i see", "of course",
    "right", "sure", "uh huh", "yeah", "yep", "yes",
)  # fmt: skip
# What people say for the other to stop, when they open with it.
HALT = (
    "alto", "basta", "calla", "callate", "calle", "callese", "corta", "escucha", "escuche",
    "espera", "espere", "lobo", "mejor", "momento", "no", "oiga", "oye", "para", "pare", "pero",
    "perdon", "perdona", "perdone", "senor lobo", "silencio", "un momento", "un segundo",
    "actually", "but", "enough", "hang on", "hey", "hold on", "listen", "mister wolf", "mr wolf",
    "quiet", "shut up", "sorry", "stop", "wait",
)  # fmt: skip
# What nobody ends with: there is more to come.
UNENDED = (
    "a", "al", "ante", "aunque", "como", "con", "cuando", "de", "del", "desde", "donde", "e", "el",
    "en", "entre", "hacia", "hasta", "la", "las", "lo", "los", "mi", "mis", "ni",
    "o", "para", "pero", "por", "porque", "pues", "que", "se", "sin", "sobre", "su", "sus",
    "tu", "tus", "un", "una", "y",
    "an", "and", "at", "because", "but", "for", "from", "if", "in", "into", "my", "of", "on", "or",
    "so", "than", "that", "the", "their", "then", "to", "when", "where", "which", "with", "your",
)  # fmt: skip
# Words past an assent that are no longer a passing remark.
ENOUGH = 3
# How much of what is heard, word after word, must be in what is being said to be its echo.
ECHO = 0.75
# How long, in seconds, a silence lasts before it is the end: after a question, after a sentence,
# and after a word that leaves it open.
ASKED, SAID, OPEN = 0.45, 0.7, 1.5


def _any(phrases: tuple[str, ...]) -> str:
    return "|".join(sorted(phrases, key=len, reverse=True))


_ASSENT = re.compile(rf"\b(?:{_any(ASSENT)})\b")
_HALT = re.compile(rf"(?:{_any(HALT)})\b")
_UNENDED = re.compile(rf"(?:^|\s)(?:{_any(UNENDED)})$")
_LETTERS = re.compile(r"[^\W_]+")
# A yes in Spanish is a single syllable, and is heard as whatever in any language sounds like it.
_YES = re.compile(r"(?:c|ci|se|sea|see|si|sig)\b(?=\W*(?:\w+\W*)?$)", re.I)


def _words(text: str) -> list[str]:
    """In lower case and with no accents: what is heard is spelled one way and another."""
    plain = unicodedata.normalize("NFD", text.lower())
    return _LETTERS.findall("".join(c for c in plain if not unicodedata.combining(c)))


def meant(heard: str, language: str) -> str:
    """What was heard, with a short answer that sounds like a yes taken for one."""
    return _YES.sub("Sí", heard, count=1) if language == "es" and _YES.match(heard) else heard


def _echoes(heard: list[str], saying: list[str]) -> bool:
    same = SequenceMatcher(None, heard, saying, autojunk=False).find_longest_match()
    return len(heard) > 1 and same.size >= ECHO * len(heard)


def breaks_in(heard: str, saying: str, done: bool, asked: bool = False) -> bool | None:
    """Whether what is heard while the other speaks is for them to stop: None while it cannot be
    told, which is never once the person is `done`.

    `saying` is what the other says, for a microphone hears it too. With a question `asked`, an
    assent is its answer.
    """
    words = _words(heard)
    if not words or _echoes(words, _words(saying)):
        return False if done else None
    beyond = _ASSENT.sub(" ", " ".join(words)).split()
    if _HALT.match(" ".join(beyond)) or len(beyond) >= ENOUGH:
        return True
    return bool(beyond) or asked if done else None


def patience(heard: str) -> float:
    """How long a silence after these words lasts, in seconds, before the person is done."""
    if heard.rstrip().endswith("?"):
        return ASKED
    return OPEN if _UNENDED.search(" ".join(_words(heard))) else SAID
