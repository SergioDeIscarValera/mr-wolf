"""The rules the persona prompt is written by: they are what keeps it reviewable line by line."""

import re

from wolf_agent.persona import WOLFE

LINES = [line for line in WOLFE.splitlines() if line and not line.startswith("#")]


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
