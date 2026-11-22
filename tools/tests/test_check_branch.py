import unittest

from check_branch import check


class CheckBranchTest(unittest.TestCase):
    def test_accepts_git_flow_names_and_directions(self) -> None:
        valid = (
            ("feature/web/chat-view", "develop"),
            ("bugfix/agent/session-resume", "develop"),
            ("backmerge/v0.1.0", "develop"),
            ("dependabot/github_actions/actions/checkout-8", "develop"),
            ("release/v0.1.0", "main"),
            ("hotfix/v0.1.1", "main"),
            ("develop", None),
        )
        for branch, base in valid:
            self.assertEqual(check(branch, base), [], branch)

    def test_rejects_bad_names_and_directions(self) -> None:
        invalid = (
            ("chat-view", None),
            ("feature/chat-view", None),
            ("feature/frontend/chat-view", None),
            ("feature/web/Chat_View", None),
            ("release/0.1.0", None),
            ("feature/web/chat-view", "main"),
            ("release/v0.1.0", "develop"),
            ("main", "develop"),
        )
        for branch, base in invalid:
            self.assertEqual(len(check(branch, base)), 1, branch)
