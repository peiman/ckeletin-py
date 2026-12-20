"""Drive the command layer in process so the gate can see it."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import chdir, redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from app.__main__ import entry
from app.commands.catalog import _flag
from app.commands.dispatch import main
from app.commands.surface import Flag
from framework.conform import main as conform_main, write_outputs
from framework.notice import Notice, look_for_update, upstream_version
from framework.release import main as release_main
from framework.update import main as update_main
from framework.update import perform, replace_framework
from tests.support import ROOT, commit_all, copy_project, git_init, temporary_env


class InProcessCliTest(unittest.TestCase):
    def test_gate_outcome_survives_json_and_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            copy_project(project)
            identity = project / "ckeletin-project.toml"
            identity.write_text('role = "implementation"\nname = "ckeletin-py"')
            # A generated project's tests have no reference reports on disk.
            self.assertEqual(write_outputs(project), [])
            reference = identity.read_bytes()
            audit = project / "gate.log"

            def check(outcome, name, strict, code):
                for gate in ("conform", "release"):
                    out, err = StringIO(), StringIO()
                    with chdir(project), redirect_stdout(out), redirect_stderr(err), temporary_env(
                        CKELETIN_REQUIRE_REFERENCE=str(strict), CKELETIN_APP_LOG_FILE=str(audit)
                    ):
                        self.assertEqual(main(["--output", "json", gate]), code, out.getvalue())
                    self.assertEqual(err.getvalue(), "")
                    envelope = json.loads(out.getvalue())
                    self.assertEqual(envelope["status"], "error" if code else "success")
                    data = envelope["error"]["details"] if code else envelope["data"]
                    self.assertEqual((data["subject"], data["outcome"]), (name, outcome))
                    record = json.loads(audit.read_text().splitlines()[-1])
                    for key in ("data", "error"):
                        self.assertEqual(envelope[key], record[key])

            check("checked", "ckeletin-py", 1, 0)
            report = project / "conformance-report.json"
            original = report.read_bytes()
            report.write_text("{}")
            check("failed", "ckeletin-py", 0, 1)
            report.write_bytes(original)
            identity.write_text('role = "derived"\nname = "demo"')
            check("skipped", "demo", 0, 0)
            check("skipped", "demo", 1, 1)
            identity.unlink()
            check("failed", None, 0, 1)
            identity.write_bytes(reference)
            check("checked", "ckeletin-py", 0, 0)

    def test_commands_run(self) -> None:
        out, err = StringIO(), StringIO()
        with temporary_env(CKELETIN_COVERAGE_CHILD="1"):
            with chdir(ROOT), redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(main([]), 0)
                self.assertEqual(main(["version"]), 0)
                self.assertEqual(main(["catalog"]), 0)
                self.assertEqual(main(["--output", "json", "hello"]), 0)
                self.assertEqual(main(["conform"]), 0)
                self.assertEqual(main(["release"]), 0)
                self.assertEqual(main(["check"]), 0)
                with self.assertRaises(SystemExit):
                    main(["update"])
                self.assertEqual(conform_main([]), 0)
                self.assertEqual(release_main([]), 0)
                self.assertEqual(conform_main(["--write"]), 0)
        self.assertIn("hello", out.getvalue())

    def test_usage_error_exits_before_a_command(self) -> None:
        with redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit):
                main(["--output", "json"])

    def test_bad_config_exits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ckeletin-project.toml").write_text("defaults = [\n", encoding="utf-8")
            err = StringIO()
            with chdir(root), redirect_stderr(err):
                code = main(["hello"])
        self.assertEqual(code, 2)
        self.assertTrue(err.getvalue())

    def test_entry_calls_the_command(self) -> None:
        old = sys.argv
        sys.argv = ["app", "hello"]
        try:
            with tempfile.TemporaryDirectory() as tmp:
                with chdir(tmp), redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                    self.assertEqual(entry(), 0)
        finally:
            sys.argv = old

    @unittest.skipUnless((ROOT / "app/public/api.py").is_file(), "No example public API")
    def test_example_public_surface(self) -> None:
        from app.public.api import surface

        self.assertEqual(surface(), "ckeletin-py")

    def test_short_flag(self) -> None:
        payload = _flag(Flag("--output", False, True, short="-o", description="text or json"))
        self.assertEqual(payload["short"], "-o")

    def test_hidden_notice_has_no_prose(self) -> None:
        self.assertEqual(Notice(False, "disabled").prose(), "")

    def test_broken_project_file_does_not_crash_the_notice(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ckeletin-project.toml").write_text("role = [\n", encoding="utf-8")
            with temporary_env(CI=None, GITHUB_ACTIONS=None, CKELETIN_NO_UPDATE_NOTICE=None):
                notice = look_for_update(root)
        self.assertEqual(notice.reason, "unavailable")

    def test_fetch_reads_a_bare_remote(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            origin = root / "origin"
            bare = root / "bare.git"
            project = root / "proj"
            (origin / "framework").mkdir(parents=True)
            (origin / "framework" / "VERSION").write_text("0.4.0\n", encoding="utf-8")
            git_init(origin)
            commit_all(origin, "version")
            subprocess.run(["git", "-C", str(origin), "switch", "-c", "stable"], check=True, capture_output=True)
            (origin / "framework" / "VERSION").write_text("0.5.0\n", encoding="utf-8")
            commit_all(origin, "stable")
            subprocess.run(
                ["git", "clone", "--bare", str(origin), str(bare)],
                check=True,
                capture_output=True,
            )
            project.mkdir()
            git_init(project)
            subprocess.run(
                ["git", "-C", str(project), "remote", "add", "origin", str(bare)],
                check=True,
                capture_output=True,
            )
            subprocess.run(["git", "-C", str(project), "fetch", "origin", "main"], check=True, capture_output=True)
            self.assertEqual(upstream_version(project), "0.5.0")
            (project / "framework").mkdir()
            (project / "framework/VERSION").write_text("0.5.0\n")
            head = subprocess.check_output(["git", "-C", str(origin), "rev-parse", "HEAD"], text=True).strip()
            previous = subprocess.check_output(["git", "-C", str(origin), "rev-parse", "main"], text=True).strip()
            (project / ".ckeletin-imported").write_text(previous + "\n")
            with temporary_env(CI=None, GITHUB_ACTIONS=None, CKELETIN_NO_UPDATE_NOTICE=None):
                notice = look_for_update(project)
            self.assertFalse(notice.update_available)
            self.assertEqual(notice.as_dict()["recorded_revision"], previous)
            self.assertEqual(notice.as_dict()["upstream_revision"], head)

    def test_missing_framework_stops(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = perform(Path(tmp) / "missing", Path(tmp) / "upstream")
        self.assertIn("framework tree is missing", result.message)
        self.assertTrue(result.stopped)

    def test_module_main_usage_and_replace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "project"
            upstream = root / "upstream"
            (project / "framework").mkdir(parents=True)
            (project / "app").mkdir()
            (project / "app" / "keep.py").write_text("keep\n", encoding="utf-8")
            (project / "framework" / "marker.py").write_text("old\n", encoding="utf-8")
            upstream.mkdir()
            (upstream / "marker.py").write_text("new\n", encoding="utf-8")
            err = StringIO()
            with redirect_stderr(err), redirect_stdout(StringIO()):
                self.assertEqual(update_main([]), 2)
                self.assertEqual(update_main([str(project), str(upstream)]), 0)
                self.assertEqual(replace_framework(project, root / "absent"), 1)
        self.assertIn("usage", err.getvalue())


if __name__ == "__main__":
    unittest.main()
