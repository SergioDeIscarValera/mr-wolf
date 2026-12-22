"""The rules the persona prompt is written by: they are what keeps it reviewable line by line."""

import re

from wolf_agent.engine import Browser
from wolf_agent.persona import BROWSER, RULES, TEMPORARY, WOLFE, browser_note
from wolf_agent.persona import LINES as FILM

LINES = [
    line for line in (RULES + BROWSER + TEMPORARY).splitlines() if line and not line.startswith("#")
]
ENTRY = re.compile(r'- When: (.+)\n  EN: "(.+)"\n  ES: "(.+)"\n')


def test_every_line_is_one_short_sentence() -> None:
    for line in LINES:
        assert len(line) <= 80, line
        assert line.endswith("."), line
        # One sentence: no full stop followed by another sentence on the same line.
        assert not re.search(r"\.\s+[A-Z]", line.replace("Mr. Wolf", "Mr Wolf")), line


def test_no_line_says_the_same_as_another() -> None:
    assert len(set(LINES)) == len(LINES)


def test_it_names_what_a_session_must_know_about_its_place() -> None:
    for fact in (
        "Winston Wolfe",
        "Mr. Wolf",
        "browser",
        "Allow and Deny",
        "usage limit",
        "restart",
    ):
        assert fact in WOLFE, fact


def test_every_line_of_the_film_has_its_moment_and_both_languages() -> None:
    entries = ENTRY.findall(FILM)
    assert len(entries) == FILM.count("- When:") >= 8
    for moment, english, spanish in entries:
        assert moment.endswith("."), moment
        assert english != spanish and len(english) < 90 and len(spanish) < 90, english
    assert len({english for _, english, _ in entries}) == len(entries)


def test_a_session_is_told_the_rules_and_then_the_lines() -> None:
    assert WOLFE.index("Use at most one line in a reply.") < WOLFE.index("- When:")


def test_a_session_with_a_browser_is_told_which_one_is_its_own() -> None:
    note = browser_note(Browser("laptop", "40cc"))
    assert 'Your browser is the one called "laptop", device id 40cc.\n' in note
    assert "Never type a password" in note and "You cannot drive any other browser" in note
    assert "wait a few seconds and select it again" in note
    # Browsers turned on with none named: the person says which.
    assert "use the one the person names" in browser_note(Browser())
    assert "Close the tabs you opened" in browser_note(Browser())
