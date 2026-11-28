import tempfile
import unittest
from pathlib import Path

from wolf import problems, read_env, unit

EXAMPLE = Path(__file__).resolve().parents[2] / "infra" / ".env.example"


class WolfTest(unittest.TestCase):
    def test_reads_names_and_values_and_skips_comments(self) -> None:
        text = "# A=1\n\nWOLF_LIMITS=five_hour=0.8,seven_day=0.5\nWOLF_MODEL=\n"
        self.assertEqual(
            read_env(text), {"WOLF_LIMITS": "five_hour=0.8,seven_day=0.5", "WOLF_MODEL": ""}
        )

    def test_the_example_only_lacks_a_real_projects_root(self) -> None:
        env = read_env(EXAMPLE.read_text())
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(problems(env | {"WOLF_PROJECTS_ROOT": root}), [])

    def test_names_every_setting_that_cannot_work(self) -> None:
        found = problems({"WOLF_PROJECTS_ROOT": "/nowhere/at/all", "WOLF_WEB_PORT": "http"})
        self.assertEqual(len(found), 3)
        self.assertIn("WOLF_WEB is 'vm'", "\n".join(problems({"WOLF_WEB": "vm"})))
        self.assertIn("WOLF_PROJECTS_ROOT is not set", problems({})[0])

    def test_the_unit_runs_the_checkout_on_its_settings(self) -> None:
        text = unit(Path("/srv/my wolf/100%"), "/usr/bin:/home/me/.local/bin")
        self.assertIn("WorkingDirectory=/srv/my wolf/100%%\n", text)
        self.assertIn("EnvironmentFile=/srv/my wolf/100%%/infra/.env\n", text)
        self.assertIn('ExecStart="/srv/my wolf/100%%/.venv/bin/uvicorn" --factory', text)
        self.assertIn("--host 127.0.0.1 --port ${WOLF_API_PORT}\n", text)
        self.assertIn('Environment="PATH=/usr/bin:/home/me/.local/bin"\n', text)
        self.assertNotIn("WOLF_WEB_DIST", text)

    def test_with_the_web_built_here_the_api_serves_it_on_the_port_of_the_web(self) -> None:
        text = unit(Path("/srv/wolf"), "/usr/bin", built=True)
        self.assertIn('Environment="WOLF_WEB_DIST=/srv/wolf/apps/wolf-web/dist"\n', text)
        self.assertIn("--host 127.0.0.1 --port ${WOLF_WEB_PORT}\n", text)


if __name__ == "__main__":
    unittest.main()
