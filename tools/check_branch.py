#!/usr/bin/env python3
"""Validate a branch name and the Git Flow direction of a pull request (CONTRIBUTING.md)."""

from __future__ import annotations

import argparse
import re
import sys

from lint_commits import SCOPES

NAME = re.compile(
    rf"^(main|develop"
    rf"|(feature|bugfix)/({'|'.join(SCOPES)})/[a-z0-9]+(-[a-z0-9]+)*"
    rf"|(release|hotfix|backmerge)/v\d+\.\d+\.\d+"
    rf"|dependabot/[\w./@+-]+)$"
)
ACCEPTS = {
    "main": ("release/", "hotfix/"),
    "develop": ("feature/", "bugfix/", "backmerge/", "dependabot/"),
}


def check(branch: str, base: str | None = None) -> list[str]:
    if NAME.match(branch) is None:
        return [
            f"'{branch}' is not a valid branch name. Expected feature/<scope>/<slug> or "
            f"bugfix/<scope>/<slug> in kebab case, with a scope from: {', '.join(SCOPES)}; "
            "or release/vX.Y.Z, hotfix/vX.Y.Z."
        ]
    if base in ACCEPTS and not branch.startswith(ACCEPTS[base]):
        return [f"'{branch}' may not target '{base}', which accepts: {', '.join(ACCEPTS[base])}"]
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--branch", required=True, help="the head branch")
    parser.add_argument("--base", help="the branch the pull request targets")
    arguments = parser.parse_args(argv)

    problems = check(arguments.branch, arguments.base)
    for problem in problems:
        print(f"::error::{problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
