import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "wolf.py"
# A release whose `up` only says whether it started: no service is touched.
STARTS = "#!/bin/sh\necho up >> ups\n"
BREAKS = "#!/bin/sh\nexit 1\n"
# Run from a commit hook, git names the index of the commit: these repositories have their own.
APART = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}


class UpdateTest(unittest.TestCase):
    """`wolf update` on a checkout of its own, against releases made here."""

    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        root = Path(self.dir.name)
        self.origin, self.here = root / "origin", root / "here"
        (self.origin / "tools").mkdir(parents=True)
        (self.origin / "infra").mkdir()
        (self.origin / "tools" / "wolf.py").write_text(TOOL.read_text())
        (self.origin / ".gitignore").write_text("infra/.env\ndata/\nups\n")
        self.git(self.origin, "init", "--quiet", "--initial-branch=main")
        self.release("v1.0.0", STARTS)
        self.git(root, "clone", "--quiet", str(self.origin), str(self.here))
        self.git(self.here, "switch", "--quiet", "--detach", "v1.0.0")
        env = f"WOLF_PROJECTS_ROOT={root}\nWOLF_WEB_PORT=1\nWOLF_API_PORT=1\n"
        (self.here / "infra").mkdir()
        (self.here / "infra" / ".env").write_text(env)

    def git(self, where: Path, *arguments: str) -> str:
        who = ("-c", "user.name=t", "-c", "user.email=t@example.com")
        done = subprocess.run(
            ("git", *who, *arguments),
            cwd=where,
            capture_output=True,
            text=True,
            check=True,
            env=APART,
        )
        return done.stdout.strip()

    def release(self, tag: str, up: str) -> None:
        (self.origin / "wolf").write_text(up)
        (self.origin / "wolf").chmod(0o755)
        self.git(self.origin, "add", "--all")
        self.git(self.origin, "commit", "--quiet", "--allow-empty", "-m", tag)
        self.git(self.origin, "tag", tag)

    def update(self, *flags: str) -> subprocess.CompletedProcess[str]:
        tool = str(self.here / "tools" / "wolf.py")
        return subprocess.run(
            (sys.executable, tool, "update", *flags), capture_output=True, text=True, env=APART
        )

    def on(self) -> str:
        return self.git(self.here, "describe", "--tags")

    def test_it_moves_to_a_release_that_starts(self) -> None:
        self.release("v1.1.0", STARTS)
        done = self.update()
        self.assertEqual((done.returncode, self.on()), (0, "v1.1.0"), done.stderr)
        said = json.loads((self.here / "data" / "update.json").read_text())
        self.assertEqual((said["tag"], said["started"]), ("v1.1.0", "yes"))

    def test_a_release_that_does_not_start_is_left_and_not_tried_again(self) -> None:
        self.release("v2.0.0", BREAKS)
        done = self.update()
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("v2.0.0 did not start. Back on v1.0.0.", done.stderr)
        # Where it was is what runs again.
        self.assertEqual((self.on(), (self.here / "ups").read_text()), ("v1.0.0", "up\n"))

        again = self.update()
        self.assertIn("Not again", again.stdout)
        self.assertEqual((self.here / "ups").read_text(), "up\n")

        # The release after it is another matter.
        self.release("v2.0.1", STARTS)
        self.assertEqual((self.update().returncode, self.on()), (0, "v2.0.1"))


if __name__ == "__main__":
    unittest.main()
