"""Exercise the same generated programs from directories they do not own."""

import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
from io import StringIO
from pathlib import Path

from framework.config import load
from framework.output import render
from framework.scaffold import init_project
from framework.update import _check_candidate
from tests.support import ROOT, run, temporary_env


class AuditTest(unittest.TestCase):
    def test_two_apps_outside_their_projects(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state, caller = root / "state", root / "caller"
            caller.mkdir()
            env = {k: v for k, v in os.environ.items() if not k.startswith("CKELETIN_")}
            env.update(XDG_STATE_HOME=str(state), LOCALAPPDATA=str(state), CI="true")
            for name in ("cedar", "lilac"):
                project = root / name
                init_project(ROOT, project, name)
                (project / "VERSION").write_text("1.2.3\n")
                with (project / "ckeletin-project.toml").open("a") as config:
                    config.write(f'app.message = "{name}"\n[project_options]\napp.region = "north"\n')
                env["PYTHONPATH"] = str(project)
                log = state / name / "logs/app.log"

                def invoke(*args, **overrides):
                    return run([sys.executable, "-B", "-m", "app", *args], caller, env | overrides)

                self.assertEqual(invoke("--help").returncode, 0)
                self.assertEqual(invoke("--bad-flag").returncode, 2)
                self.assertFalse(log.exists())
                for mode in ("text", "json"):
                    result = invoke("--output", mode, "hello")
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertFalse((caller / "logs").exists())
                rows = [json.loads(line) for line in log.read_text().splitlines()]
                self.assertEqual([row["command"] for row in rows], ["hello", "hello"])
                if os.name == "posix":
                    self.assertEqual(stat.S_IMODE(log.stat().st_mode), 0o600)
                    self.assertEqual(stat.S_IMODE(log.parent.stat().st_mode), 0o700)
                    caller.chmod(0o555)
                    try:
                        self.assertEqual(invoke("hello").returncode, 0)
                    finally:
                        caller.chmod(0o755)
                # A different project's identity and defaults must not redirect this app.
                foreign = caller / "ckeletin-project.toml"
                foreign.write_text('name = "other"\n[defaults]\napp.log_file = "other.log"\n')
                before = log.read_bytes()
                (caller / "VERSION").write_text("9.9.9\n")
                (caller / "local.toml").write_text('[options]\napp.region = "south"\n')
                self.assertIn(name, invoke("--help").stdout)
                for command, field, expected in (("hello", "message", name), ("catalog", "name", name),
                                                 ("version", "version", "1.2.3")):
                    result = invoke("--output", "json", "--config", "local.toml", command)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(result.stdout)["data"][field], expected)
                foreign.write_text("[broken")
                self.assertEqual(invoke().stdout, name + "\n")
                self.assertFalse((caller / "other.log").exists())
                self.assertNotEqual(log.read_bytes(), before)
                foreign.unlink()
                before = log.read_bytes()
                self.assertEqual(invoke("--help").returncode, 0)
                custom = f"custom-{name}.log"
                result = invoke("hello", CKELETIN_APP_LOG_FILE=custom)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue((caller / custom).is_file())
                self.assertEqual(log.read_bytes(), before)
                blocked = root / "file"
                blocked.touch()
                result = invoke("--output", "json", "hello",
                                XDG_STATE_HOME=str(blocked), LOCALAPPDATA=str(blocked))
                self.assertEqual(result.returncode, 1)
                self.assertEqual(json.loads(result.stdout)["error"]["code"], "audit_log")
                self.assertFalse((caller / "logs").exists())

    def test_preview_keeps_catalog_out_of_user_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project, preview = root / "cedar", root / "preview"
            init_project(ROOT, project, "cedar")
            shutil.copytree(project / "framework", preview / "framework")
            state = root / "user"
            with temporary_env(CKELETIN_APP_LOG_FILE=None, XDG_STATE_HOME=str(state),
                               LOCALAPPDATA=str(state)):
                self.assertIsNone(_check_candidate(project, preview))
            self.assertFalse((state / "cedar/logs/app.log").exists())

    def test_log_overrides_keep_their_precedence_and_relative_paths(self):
        with tempfile.TemporaryDirectory() as tmp, temporary_env(CKELETIN_APP_LOG_FILE=None):
            root = Path(tmp)
            (root / "ckeletin-project.toml").write_text(
                'name = "example"\n[defaults]\napp.log_file = "logs/app.log"\n'
            )
            config = root / "options.toml"
            config.write_text('[options]\napp.log_file = "explicit.log"\n')
            for path, target in ((None, "logs/app.log"), (config, "explicit.log")):
                code = render(command="hello", data={}, text="hi", out=StringIO(),
                              settings=load(root, output="text", config_path=path))
                self.assertEqual(code, 0)
                self.assertEqual(json.loads((root / target).read_text())["command"], "hello")
                if os.name == "posix":
                    self.assertEqual(stat.S_IMODE((root / target).stat().st_mode), 0o600)

    @unittest.skipUnless(os.name == "posix", "POSIX permissions")
    def test_refuse_exposed_or_linked_default_without_modifying_it(self):
        with tempfile.TemporaryDirectory() as tmp, temporary_env(
            CKELETIN_APP_LOG_FILE=None, XDG_STATE_HOME=tmp,
        ):
            root = Path(tmp)
            (root / "ckeletin-project.toml").write_text('name = "demo"\n')
            target = root / "demo/logs/app.log"
            target.parent.mkdir(parents=True, mode=0o700)
            other = root / "other"
            other.write_text("unchanged")
            for linked in (False, True):
                if linked:
                    target.symlink_to(other)
                else:
                    target.write_text("unchanged")
                    target.chmod(0o644)
                out = StringIO()
                self.assertEqual(render(command="save", data={}, text="saved",
                                        settings=load(root, output="json"), out=out), 1)
                self.assertEqual(json.loads(out.getvalue())["error"]["code"], "audit_log")
                self.assertEqual(target.read_text(), "unchanged")
                target.unlink()

    def test_late_audit_failure_never_repeats_output(self):
        for fault in ("write", "short", "close"):
            for mode in ("text", "json"):
                with self.subTest(fault=fault, mode=mode), tempfile.TemporaryDirectory() as tmp:
                    class Log(StringIO):
                        def write(self, text):
                            if fault == "write":
                                raise OSError(28, "disk full")
                            return super().write(text[:-1] if fault == "short" else text)

                        def close(self):
                            super().close()
                            if fault == "close":
                                raise OSError(28, "disk full")

                    log, out, err = Log(), StringIO(), StringIO()
                    code = render(command="save", data={"id": 7}, text="saved\n",
                                  settings=load(Path(tmp), output=mode), out=out, err=err,
                                  opener=lambda *args, **kwargs: log)
                    self.assertTrue(log.closed)
                    self.assertNotEqual(code, 0)
                    self.assertIn("audit", err.getvalue())
                    self.assertIn("retry", err.getvalue())
                    if mode == "json":
                        self.assertEqual(json.loads(out.getvalue())["data"], {"id": 7})
                    else:
                        self.assertEqual(out.getvalue(), "saved\n")
