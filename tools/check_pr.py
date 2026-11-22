#!/usr/bin/env python3
"""Hold a pull request to its size and description limits (CONTRIBUTING.md).

Reads HEAD_REF, PR_BODY and PR_LABELS (comma separated) from the environment.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import PurePath

MAX_LINES = 400
OVERSIZE_LABEL = "large-pr"
SIZED = ("feature/", "bugfix/")
GENERATED = ("uv.lock", "pnpm-lock.yaml")
DESCRIPTION_LENGTH = range(40, 1501)
HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
ATTRIBUTION = re.compile(r"generated with|co-authored-by", re.IGNORECASE)
SECTIONS = ("## What", "## Why", "## Evidence")


def changed_lines(numstat: str) -> int:
    total = 0
    for line in numstat.splitlines():
        added, deleted, path = line.split("\t", 2)
        if added != "-" and PurePath(path).name not in GENERATED:
            total += int(added) + int(deleted)
    return total


def check_size(lines: int, labels: list[str]) -> list[str]:
    if lines <= MAX_LINES or OVERSIZE_LABEL in labels:
        return []
    return [
        f"{lines} changed lines, the limit is {MAX_LINES}. Split it, or justify it in the "
        f"description and add the '{OVERSIZE_LABEL}' label."
    ]


def check_description(body: str) -> list[str]:
    text = HTML_COMMENT.sub("", body).strip()
    problems = []
    if len(text) not in DESCRIPTION_LENGTH:
        problems.append(
            f"the description is {len(text)} characters, allowed is "
            f"{DESCRIPTION_LENGTH.start} to {DESCRIPTION_LENGTH.stop - 1}"
        )
    if ATTRIBUTION.search(text):
        problems.append("the description carries no tool attribution and no co-authors")
    return problems


def check_sections(body: str) -> list[str]:
    lines = [line.strip() for line in body.splitlines()]
    missing = [section for section in SECTIONS if section not in lines]
    return [f"the description lacks the template section: {section}" for section in missing]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--range", required=True, help="base...head, as git diff reads it")
    arguments = parser.parse_args(argv)

    head = os.environ["HEAD_REF"]
    if head.startswith("dependabot/"):
        return 0
    problems = check_description(os.environ.get("PR_BODY", ""))
    if head.startswith(SIZED):
        problems += check_sections(os.environ.get("PR_BODY", ""))
        numstat = subprocess.run(
            ["git", "diff", "--numstat", arguments.range],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        labels = os.environ.get("PR_LABELS", "").split(",")
        problems += check_size(changed_lines(numstat), labels)

    for problem in problems:
        print(f"::error::{problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
