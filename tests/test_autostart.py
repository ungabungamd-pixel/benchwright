"""`benchwright install` for Lemonade: the log-in entry on each kind of machine, the background server's command,
and `serve` stepping aside when one is already running."""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from benchwright import autostart as A
from benchwright import cli


class Entry(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.env = mock.patch.dict(os.environ, {"BENCHWRIGHT_HOME": self.home})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def test_the_server_command(self):
        argv = A.serve_argv("gpu-8gb", 13306)
        self.assertEqual(argv[1:], ["-m", "benchwright", "-p", "gpu-8gb", "serve", "--port", "13306",
                                    "--log", str(Path(self.home) / ".benchwright" / "serve.log")])
        self.assertEqual(A.serve_argv("gpu-8gb", 13306, "Qwen3.6-35B-A3B-GGUF")[3:5], ["-m", "Qwen3.6-35B-A3B-GGUF"])

    def test_macos_launch_agent(self):
        with mock.patch.object(A, "platform", return_value="macos"):
            A.enable("gpu-16gb", 13306)
            p = Path(self.home) / "Library" / "LaunchAgents" / "ai.benchwright.serve.plist"
            text = p.read_text(encoding="utf-8")
            self.assertIn("<string>gpu-16gb</string>", text)
            self.assertIn("<key>RunAtLoad</key><true/>", text)
            self.assertEqual(A.enabled(), str(p))
            with mock.patch("subprocess.run"):
                self.assertEqual(A.disable(), [f"removed {p}"])
            self.assertFalse(p.exists())

    def test_linux_systemd_user_service(self):
        with mock.patch.object(A, "platform", return_value="linux"), mock.patch.object(A, "_systemd", return_value=True), \
                mock.patch("subprocess.run") as run:
            A.enable("gpu-8gb", 13306)
            unit = Path(self.home) / ".config" / "systemd" / "user" / "benchwright.service"
            self.assertIn("ExecStart=", unit.read_text(encoding="utf-8"))
            self.assertIn(["systemctl", "--user", "enable", "benchwright.service"], [c.args[0] for c in run.call_args_list])
            A.disable()
            self.assertFalse(unit.exists())

    def test_linux_without_systemd_uses_xdg_autostart(self):
        with mock.patch.object(A, "platform", return_value="linux"), mock.patch.object(A, "_systemd", return_value=False):
            A.enable("gpu-8gb", 13306)
            d = Path(self.home) / ".config" / "autostart" / "benchwright.desktop"
            self.assertIn("Exec=", d.read_text(encoding="utf-8"))
            A.disable()
            self.assertFalse(d.exists())

    def test_dry_run_writes_nothing(self):
        with mock.patch.object(A, "platform", return_value="macos"):
            A.enable("gpu-8gb", 13306, dry_run=True)
        self.assertFalse((Path(self.home) / "Library").exists())


class Stop(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.env = mock.patch.dict(os.environ, {"BENCHWRIGHT_HOME": self.home})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def test_only_the_process_its_pid_file_names_and_only_if_it_is_benchwright_serve(self):
        A.pid_file().write_text("4242", encoding="utf-8")
        with mock.patch.object(A, "running", return_value={"service": "benchwright"}), \
                mock.patch.object(A, "_command_line", return_value="C:\\Windows\\notepad.exe"), \
                mock.patch("subprocess.run") as run, mock.patch("os.kill") as kill:
            self.assertIn("is not it", A.stop_now(13306))
        run.assert_not_called()
        kill.assert_not_called()

    def test_no_pid_file_stops_nothing(self):
        with mock.patch.object(A, "running", return_value={"service": "benchwright"}), \
                mock.patch("subprocess.run") as run, mock.patch("os.kill") as kill:
            self.assertIn("not started by", A.stop_now(13306))
        run.assert_not_called()
        kill.assert_not_called()

    def test_uninstall_leaves_a_running_design_alone(self):
        with mock.patch.object(A, "running", return_value={"service": "benchwright", "busy": True}), \
                mock.patch.object(A, "disable") as dis, mock.patch.object(A, "stop_now") as stop:
            self.assertEqual(cli.cmd_uninstall(SimpleNamespace(port=13306, force=False, profile=None)), 1)
        dis.assert_not_called()
        stop.assert_not_called()

    def test_install_does_not_restart_a_busy_server(self):
        with mock.patch.object(A, "running", return_value={"service": "benchwright", "busy": True}), \
                mock.patch("subprocess.run") as run, mock.patch("subprocess.Popen") as popen:
            self.assertIn("working on a design", A.start_service("gpu-8gb", 13306))
        run.assert_not_called()
        popen.assert_not_called()

    def test_recognizes_the_server(self):
        self.assertTrue(A.is_benchwright_serve('"C:\\venv\\Scripts\\pythonw.exe" -m benchwright -p gpu-8gb serve '
                                               '--port 13306 --log "C:\\Users\\a\\.benchwright\\serve.log"'))
        self.assertFalse(A.is_benchwright_serve("python -m benchwright design a lamp"))
        self.assertFalse(A.is_benchwright_serve(""))


class Install(unittest.TestCase):
    def args(self, **kw):
        base = dict(profile="gpu-8gb", model=None, target=None, port=13306, no_pull=True, dry_run=False, command=None,
                    no_cad=True)
        base.update(kw)
        return SimpleNamespace(**base)

    def test_lemonade_not_running(self):
        from benchwright.lemonade import LemonadeError
        c = mock.Mock()
        c.health.side_effect = LemonadeError(0, "connection refused")
        with mock.patch.object(cli, "_client", return_value=c), mock.patch.object(A, "enable") as en:
            self.assertEqual(cli.cmd_install(self.args()), 1)
        en.assert_not_called()

    def test_install_adds_the_entry_and_starts_it(self):
        c = mock.Mock()
        c.model_names.return_value = ["Qwen3.5-4B-GGUF", "benchwright.Benchwright"]
        with mock.patch.object(cli, "_client", return_value=c), \
                mock.patch.object(A, "enable", return_value="starts at log-in") as en, \
                mock.patch.object(A, "start_service", return_value="started") as st:
            self.assertEqual(cli.cmd_install(self.args(model="M")), 0)
        en.assert_called_once_with("gpu-8gb", 13306, "M")
        st.assert_called_once_with("gpu-8gb", 13306, "M")

    def test_cad_extra_comes_from_the_package_metadata(self):
        from benchwright import extras
        reqs = extras.requirements("cad")
        self.assertIn("cadquery==2.8.0", reqs)               # the pins pyproject.toml states, one list
        self.assertTrue(all(";" not in r for r in reqs))

    def test_cad_extra_from_a_source_folder(self):
        from importlib import metadata
        from benchwright import extras
        with mock.patch.object(extras.metadata, "requires", side_effect=metadata.PackageNotFoundError("benchwright")):
            self.assertIn("cadquery==2.8.0", extras.requirements("cad"))   # read from the pyproject.toml beside it

    def test_cad_is_installed_when_missing(self):
        from benchwright import extras
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            return SimpleNamespace(returncode=0, stdout="Successfully installed cadquery", stderr="")
        state = {"missing": ["cadquery", "OCP"]}
        with mock.patch.object(extras, "missing", side_effect=lambda *a: state["missing"]), \
                mock.patch.object(extras, "cad_works", return_value=True), \
                mock.patch.object(extras.subprocess, "run", side_effect=lambda *a, **k: (state.update(missing=[]),
                                                                                       run(*a, **k))[1]):
            self.assertTrue(cli._ensure_cad())
        self.assertEqual(calls[0][1:5], ["-P", "-m", "pip", "install"])   # the current folder stays off the path
        self.assertIn("cadquery==2.8.0", calls[0])

    def test_cad_already_there_installs_nothing(self):
        from benchwright import extras
        with mock.patch.object(extras, "missing", return_value=[]), \
                mock.patch.object(extras, "cad_works", return_value=True), \
                mock.patch.object(extras, "install") as ins:
            self.assertTrue(cli._ensure_cad())
        ins.assert_not_called()

    def test_install_stops_when_cad_fails(self):
        from benchwright import extras
        c = mock.Mock()
        with mock.patch.object(cli, "_client", return_value=c), \
                mock.patch.object(extras, "missing", return_value=["cadquery"]), \
                mock.patch.object(extras, "install", return_value=(False, "no matching distribution")), \
                mock.patch.object(A, "enable") as en:
            self.assertEqual(cli.cmd_install(self.args(no_cad=False)), 1)
        en.assert_not_called()                               # nothing is added to Lemonade that cannot design

    def test_agent_target_skips_lemonade(self):
        with mock.patch.object(cli, "_install_lemonade") as lem, mock.patch("benchwright.install.install", return_value=0):
            cli.cmd_install(self.args(target=["claude"]))
        lem.assert_not_called()


class Serve(unittest.TestCase):
    def test_steps_aside_when_one_is_running(self):
        from benchwright import serve as S
        with mock.patch.object(A, "running", return_value={"service": "benchwright"}), \
                mock.patch.object(S, "Server") as srv:
            self.assertEqual(S.serve("gpu-8gb", port=13399, do_register=False), 0)
        srv.assert_not_called()


if __name__ == "__main__":
    unittest.main()
