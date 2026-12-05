import unittest

from lint_commits import DEPENDABOT, MR_WOLF, lint

VALID = "feat(agent): stream the session's tool calls to the chat"


class LintTest(unittest.TestCase):
    def test_accepts_the_convention(self) -> None:
        for message in (VALID, "feat(contracts)!: rename the session event", f"{VALID}\n# note"):
            self.assertEqual(lint(message), [], message)

    def test_accepts_what_git_writes(self) -> None:
        self.assertEqual(lint("Merge pull request #3 from owner/feature/web/chat\n\ntitle"), [])

    def test_rejects_each_broken_rule(self) -> None:
        broken = (
            "",
            "add the chat",
            "feature(web): add the chat view",
            "feat(frontend): add the chat view",
            "feat(web): Add the chat view",
            "feat(web): add the chat view.",
            "feat(web): too short",
            f"feat(web): {'x' * 73}",
            f"{VALID}\n\nA body.",
            f"{VALID}\n\nCo-Authored-By: Someone <someone@example.com>",
        )
        for message in broken:
            self.assertEqual(len(lint(message)), 1, message)

    def test_mr_wolf_is_the_one_co_author_allowed(self) -> None:
        self.assertEqual(lint(f"{VALID}\n\n{MR_WOLF}"), [])
        self.assertEqual(len(lint(f"{VALID}\n\nA body.\n\n{MR_WOLF}")), 1)

    def test_dependabot_may_write_a_body(self) -> None:
        message = "build(repo): bump the action from 1 to 2\n\nBumps the action."
        self.assertEqual(lint(message, DEPENDABOT), [])

    def test_dependabot_may_write_a_long_subject(self) -> None:
        message = "build(repo): update the requirement" + " from one range to another" * 3
        self.assertEqual(lint(message, DEPENDABOT), [])
        self.assertNotEqual(lint(message), [])
