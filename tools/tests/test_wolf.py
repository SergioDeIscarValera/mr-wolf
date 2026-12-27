import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

import wolf
from wolf import free, last_update, latest, move, problems, read_env, set_env, unit, update_units

EXAMPLE = Path(__file__).resolve().parents[2] / "infra" / ".env.example"
PORTS = {"WOLF_WEB_PORT": "8090", "WOLF_API_PORT": "8000"}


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
        self.assertIn("WOLF_VOICE is 'yes'", "\n".join(problems({"WOLF_VOICE": "yes"})))

    def test_listening_beyond_this_machine_takes_a_password(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            env = read_env(EXAMPLE.read_text()) | {"WOLF_PROJECTS_ROOT": root}
            self.assertEqual(problems(env | {"WOLF_WEB_HOST": "127.0.0.1"}), [])
            for host in ("192.168.195.201", "0.0.0.0"):  # noqa: S104 -- the case under test
                found = problems(env | {"WOLF_WEB_HOST": host})
                self.assertIn("no password is set", found[0], host)
                secured = {"WOLF_WEB_HOST": host, "WOLF_PASSWORD_HASH": "h", "WOLF_SECRET": "s"}
                self.assertEqual(problems(env | secured), [])
            self.assertIn("not an address", problems(env | {"WOLF_WEB_HOST": "my-server"})[0])

    def test_https_takes_a_name_a_certificate_and_its_key(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            cert, key = Path(root) / "cert.pem", Path(root) / "key.pem"
            env = read_env(EXAMPLE.read_text()) | {"WOLF_PROJECTS_ROOT": root}
            env |= {"WOLF_WEB_NAME": "wolf.example.org", "WOLF_TLS_CERT": str(cert)}
            self.assertIn("WOLF_TLS_KEY not set", problems(env)[0])
            env["WOLF_TLS_KEY"] = str(key)
            cert.touch()
            self.assertEqual(
                problems(env), [f"WOLF_TLS_KEY is not a file this user can read: {key}"]
            )
            key.touch()
            self.assertEqual(problems(env), [])
            self.assertEqual(wolf.public(env), "https://wolf.example.org:8080")
            self.assertEqual(wolf.address(env), "https://127.0.0.1:8080")

    def test_a_deployment_starts_without_the_speech_model_it_could_not_fetch(self) -> None:
        said = StringIO()
        failed = subprocess.CompletedProcess((), 1)
        with mock.patch.object(subprocess, "run", return_value=failed), redirect_stdout(said):
            wolf.fetch_voice()
        self.assertIn("may not hear or speak", said.getvalue())

    def test_only_what_serves_the_web_gets_the_certificate(self) -> None:
        tls = (Path("/srv/100%/cert.pem"), Path("/srv/key.pem"))
        given = '--cert "/srv/100%%/cert.pem" --key "/srv/key.pem"\n'
        self.assertIn(given, unit(Path("/srv/wolf"), "/usr/bin", built=True, tls=tls))
        self.assertNotIn("--cert", unit(Path("/srv/wolf"), "/usr/bin", tls=tls))
        env = {"WOLF_TLS_CERT": "/c", "WOLF_TLS_KEY": "/k"}
        self.assertIn(str(wolf.REPO / "infra" / "compose.tls.yaml"), wolf.compose(env))

    def test_a_setting_is_replaced_where_it_was_or_added(self) -> None:
        text = "# kept\nWOLF_SECRET=old\nWOLF_MODEL=\n"
        self.assertEqual(
            set_env(text, {"WOLF_SECRET": "new", "WOLF_PASSWORD_HASH": "scrypt:a:b"}),
            "# kept\nWOLF_SECRET=new\nWOLF_MODEL=\nWOLF_PASSWORD_HASH=scrypt:a:b\n",
        )

    def test_the_latest_release_is_the_highest_version_not_the_last_listed(self) -> None:
        refs = (
            "aaa\trefs/tags/v0.9.0\nbbb\trefs/tags/v0.10.0\nccc\trefs/tags/v0.2.1\n"
            "ddd\trefs/tags/v1.0.0-rc1\neee\trefs/tags/nightly\n"
        )
        self.assertEqual(latest(refs), "v0.10.0")
        self.assertIsNone(latest("eee\trefs/tags/nightly\n"))

    def test_a_release_that_starts_is_where_it_stays(self) -> None:
        went: list[str] = []
        self.assertTrue(move("v2", "abc", went.append, lambda: went.append("up")))
        self.assertEqual(went, ["v2", "up"])

    def test_a_release_that_does_not_start_is_left_for_where_it_was(self) -> None:
        went: list[str] = []

        def start() -> None:
            went.append("up")
            if went[-2] == "v2":
                raise subprocess.CalledProcessError(1, "wolf up")

        self.assertFalse(move("v2", "abc", went.append, start))
        self.assertEqual(went, ["v2", "up", "abc", "up"])

    def test_what_the_last_update_did_is_read_from_beside_the_sessions(self) -> None:
        with tempfile.TemporaryDirectory() as data:
            env = {"WOLF_DATA_DIR": data}
            self.assertEqual(last_update(env), {})
            said = {"tag": "v2", "started": "no", "on": "2026-01-01"}
            (Path(data) / "update.json").write_text(json.dumps(said))
            self.assertEqual(last_update(env), said)
            (Path(data) / "update.json").write_text("half a fi")
            self.assertEqual(last_update(env), {})

    def test_an_update_waits_for_the_sessions_to_be_done(self) -> None:
        asked = iter([True, True, False])
        pauses: list[int] = []
        self.assertTrue(free(lambda: next(asked), 60, lambda: pauses.append(1)))
        self.assertEqual(len(pauses), 2)

    def test_an_update_that_waits_makes_one_tls_context_for_all_its_looks(self) -> None:
        self.assertIs(wolf.itself(), wolf.itself())

    def test_an_update_does_not_wait_for_ever(self) -> None:
        self.assertFalse(free(lambda: True, 0, lambda: None))

    def test_an_update_that_gave_up_says_whom_it_would_cut(self) -> None:
        sessions = [
            {"title": "Tyres", "project": "car", "state": "idle", "background": True},
            {"title": None, "project": "house", "state": "busy", "background": False},
            {"title": "Quiet", "project": "car", "state": "idle", "background": False},
        ]
        with (
            tempfile.TemporaryDirectory() as data,
            mock.patch.object(wolf, "ask", return_value=sessions),
        ):
            env = {"WOLF_DATA_DIR": data}
            wolf.note(env, "v2", "waits", wolf.at_work(env))
            said = wolf.told(last_update(env))
        self.assertIn("v2 gave up waiting", said)
        self.assertIn("for “Tyres”, “house”.", said)

    def test_a_deployment_with_a_name_has_units_and_a_project_of_its_own(self) -> None:
        self.assertEqual(wolf.names({}), ("wolf-api.service", "wolf-update"))
        self.assertEqual(wolf.names({"WOLF_NAME": "trial"}), ("trial-api.service", "trial-update"))
        self.assertIn(
            "trial-update.timer", update_units(Path("/srv/t"), "/usr/bin", "trial-update")
        )
        self.assertEqual(wolf.compose({}), wolf.COMPOSE)
        self.assertEqual(wolf.compose({"WOLF_NAME": "trial"})[-2:], ("--project-name", "trial"))
        self.assertIn("WOLF_NAME is 'My Wolf'", "\n".join(problems({"WOLF_NAME": "My Wolf"})))

    def test_status_names_a_deployment_that_has_a_name(self) -> None:
        def said(env: dict[str, str]) -> str:
            out = StringIO()
            with (
                mock.patch.multiple(
                    wolf,
                    settings=lambda: env,
                    healthy=lambda url, seconds: True,
                    lingers=lambda: True,
                    measured=lambda service: "",
                    git=lambda *arguments: "v1.0.0",
                    last_update=lambda env: {},
                ),
                redirect_stdout(out),
            ):
                wolf.status()
            return out.getvalue()

        self.assertTrue(said({**PORTS, "WOLF_NAME": "trial"}).startswith("deployment: trial\n"))
        self.assertNotIn("deployment:", said(PORTS))

    def test_the_checkout_a_unit_runs_is_read_back_from_it(self) -> None:
        self.assertEqual(
            wolf.home(unit(Path("/srv/my wolf/100%"), "/usr/bin")), "/srv/my wolf/100%"
        )
        self.assertEqual(wolf.home("[Unit]\n"), "")

    def test_the_update_runs_daily_from_the_checkout(self) -> None:
        units = update_units(Path("/srv/my wolf"), "/usr/bin")
        self.assertIn('ExecStart="/srv/my wolf/wolf" update --wait\n', units["wolf-update.service"])
        self.assertIn("Type=oneshot\n", units["wolf-update.service"])
        self.assertIn("OnCalendar=daily\n", units["wolf-update.timer"])
        self.assertIn("Persistent=true\n", units["wolf-update.timer"])

    def test_the_unit_runs_the_checkout_on_its_settings(self) -> None:
        text = unit(Path("/srv/my wolf/100%"), "/usr/bin:/home/me/.local/bin")
        self.assertIn("WorkingDirectory=/srv/my wolf/100%%\n", text)
        self.assertIn("EnvironmentFile=/srv/my wolf/100%%/infra/.env\n", text)
        self.assertIn('ExecStart="/srv/my wolf/100%%/.venv/bin/wolf-api" --host', text)
        self.assertIn("--host 127.0.0.1 --port ${WOLF_API_PORT}\n", text)
        self.assertIn('Environment="PATH=/usr/bin:/home/me/.local/bin"\n', text)
        self.assertNotIn("WOLF_WEB_DIST", text)
        self.assertIn('Environment="WOLF_DATA_DIR=/srv/my wolf/100%%/data"\n', text)

    def test_a_process_ended_for_memory_does_not_take_the_api_with_it(self) -> None:
        text = unit(Path("/srv/wolf"), "/usr/bin")
        self.assertIn("OOMPolicy=continue\n", text)
        self.assertIn("MemoryMax=50%\nMemorySwapMax=0\n", text)
        self.assertIn("MemoryMax=8G\n", unit(Path("/srv/wolf"), "/usr/bin", memory="8G"))
        self.assertEqual(problems({**PORTS, "WOLF_MEMORY": "8G"}), problems(PORTS))
        for wrong in ("0%", "150%", "lots", "8"):
            self.assertIn(
                f"WOLF_MEMORY is {wrong!r}", "\n".join(problems({**PORTS, "WOLF_MEMORY": wrong}))
            )

    def test_status_says_the_memory_the_deployment_holds(self) -> None:
        shown = "MemoryCurrent=1073741824\nMemoryPeak=4831838208\nMemoryMax=8589934592\n"
        self.assertEqual(wolf.memory(shown), "memory: 1.0G of 8.0G, 4.5G at most since it started")
        self.assertIn("1.0G of no limit", wolf.memory(shown.replace("8589934592", "infinity")))
        self.assertEqual(wolf.memory("MemoryCurrent=[not set]\n"), "")

    def test_with_the_web_built_here_the_api_serves_it_on_the_port_of_the_web(self) -> None:
        text = unit(Path("/srv/wolf"), "/usr/bin", built=True)
        self.assertIn('Environment="WOLF_WEB_DIST=/srv/wolf/apps/wolf-web/dist"\n', text)
        self.assertIn("--host 127.0.0.1 --port ${WOLF_WEB_PORT}\n", text)

    def test_only_a_built_web_puts_the_api_on_the_address_of_the_web(self) -> None:
        built = unit(Path("/srv/wolf"), "/usr/bin", built=True, host="192.168.195.201")
        self.assertIn("--host 192.168.195.201 --port ${WOLF_WEB_PORT}\n", built)
        behind = unit(Path("/srv/wolf"), "/usr/bin", built=False, host="192.168.195.201")
        self.assertIn("--host 127.0.0.1 --port ${WOLF_API_PORT}\n", behind)


if __name__ == "__main__":
    unittest.main()
