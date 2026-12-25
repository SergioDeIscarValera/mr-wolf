#!/usr/bin/env python3
"""Validate commit messages: one line, `type(scope): subject` (CONTRIBUTING.md)."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

TYPES = ("feat", "fix", "docs", "test", "refactor", "perf", "build", "ci", "chore", "revert")
SCOPES = ("web", "api", "agent", "voice", "libs", "database", "contracts", "infra", "tools", "repo")
SUBJECT_LENGTH = range(10, 73)

HEADER = re.compile(r"^(?P<type>[a-z]+)\((?P<scope>[a-z-]+)\)!?: (?P<subject>.+)$")
SCISSORS = "# ------------------------ >8 ------------------------"
GIT_GENERATED = ("Merge ", 'Revert "', "fixup!", "squash!", "amend!")
DEPENDABOT = "49699333+dependabot[bot]@users.noreply.github.com"
# Git adds it to every commit of a Mr. Wolf session (WOLF_COAUTHOR): the one trailer allowed.
MR_WOLF = "Co-Authored-By: Mr. Wolf <365276186+mr-wolf-agent[bot]@users.noreply.github.com>"


def lint(text: str, author: str = "") -> list[str]:
    kept = text.split(SCISSORS)[0].splitlines()
    lines = [line for line in kept if line.strip() and not line.startswith("#")]
    if not lines:
        return ["the message is empty"]
    if lines[0].startswith(GIT_GENERATED):
        return []
    if len(lines) > 1 and lines[-1] == MR_WOLF:
        lines.pop()

    problems = []
    if len(lines) > 1 and author != DEPENDABOT:
        problems.append("one line only: no body, no trailers, no co-authors")
    match = HEADER.match(lines[0])
    if match is None:
        return [*problems, "the header must be 'type(scope): subject'"]

    subject = match["subject"]
    if match["type"] not in TYPES:
        problems.append(f"type '{match['type']}' is not one of: {', '.join(TYPES)}")
    if match["scope"] not in SCOPES:
        problems.append(f"scope '{match['scope']}' is not one of: {', '.join(SCOPES)}")
    if len(subject) not in SUBJECT_LENGTH and author != DEPENDABOT:
        problems.append(
            f"the subject is {len(subject)} characters, allowed is "
            f"{SUBJECT_LENGTH.start} to {SUBJECT_LENGTH.stop - 1}"
        )
    if subject != subject.strip() or subject[0].isupper() or subject.endswith("."):
        problems.append("the subject starts in lower case and ends without a full stop or space")
    return problems


def commits_in_range(revision_range: str) -> list[tuple[str, str]]:
    log = subprocess.run(
        ["git", "log", "--format=%ae%x00%B%x1e", revision_range],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [tuple(entry.strip().split("\x00", 1)) for entry in log.split("\x1e") if entry.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", type=Path, help="a file holding one commit message")
    source.add_argument("--message", help="one commit message")
    source.add_argument("--range", help="a git revision range")
    arguments = parser.parse_args(argv)

    if arguments.range:
        commits = commits_in_range(arguments.range)
    else:
        commits = [("", arguments.message or arguments.file.read_text(encoding="utf-8"))]

    rejected = 0
    for author, message in commits:
        if problems := lint(message, author):
            rejected += 1
            print(f"\n{message.strip().splitlines()[0]}", file=sys.stderr)
            print("\n".join(f"  {problem}" for problem in problems), file=sys.stderr)
    return 1 if rejected else 0


if __name__ == "__main__":
    sys.exit(main())
