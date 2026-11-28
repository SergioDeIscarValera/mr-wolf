import unittest

from check_pr import (
    MAX_LINES,
    OVERSIZE_LABEL,
    changed_lines,
    check_description,
    check_sections,
    check_size,
)

BODY = "## What\n\nThe chat streams the session's tool calls as they happen."


class CheckPrTest(unittest.TestCase):
    def test_counts_added_and_deleted_without_generated_or_binary(self) -> None:
        numstat = "10\t5\ttools/a.py\n900\t0\tuv.lock\n-\t-\tdocs/logo.png\n3\t0\tapps/b.tsx"
        self.assertEqual(changed_lines(numstat), 18)

    def test_size_limit_yields_only_to_the_label(self) -> None:
        self.assertEqual(check_size(MAX_LINES, []), [])
        self.assertEqual(len(check_size(MAX_LINES + 1, [])), 1)
        self.assertEqual(check_size(MAX_LINES + 1, [OVERSIZE_LABEL]), [])

    def test_description_keeps_the_sections_of_the_template(self) -> None:
        self.assertEqual(check_sections(f"{BODY}\n\n## Why\n\nSo.\n\n## Evidence\n\nRan."), [])
        self.assertEqual(
            check_sections(f"{BODY}\n\nWhy: so."),
            [
                "the description lacks the template section: ## Why",
                "the description lacks the template section: ## Evidence",
            ],
        )

    def test_description_is_present_short_and_unattributed(self) -> None:
        self.assertEqual(check_description(f"<!-- what changed -->\n{BODY}"), [])
        self.assertEqual(len(check_description("<!-- what changed -->")), 1)
        self.assertEqual(len(check_description("x" * 1501)), 1)
        self.assertEqual(len(check_description(f"{BODY}\n\nGenerated with a tool")), 1)
