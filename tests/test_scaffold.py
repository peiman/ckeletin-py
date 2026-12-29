"""Scaffold init drops the reference project's own conformance truth."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from framework.checks.agents import find_agent_violations
from framework.checks.changelog import find_changelog_violations
from framework.conform import run_conform
from framework.release import release_gate
from framework.scaffold import classify, init_project
from tests.support import ROOT, copy_project


class ScaffoldTest(unittest.TestCase):
    def test_classification_uses_four_owners(self) -> None:
        self.assertEqual(classify("framework/config.py"), "framework-owned")
        self.assertEqual(classify("app/logic/greeting.py"), "consumer-owned")
        self.assertEqual(classify("conformance-report.json"), "generated-evidence")
        self.assertEqual(classify("RESULTS.md"), "upstream-only")

    def test_generated_guides_prepare_the_first_test_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "demo"
            init_project(ROOT, project, "demo")
            self.assertTrue((project / "requirements.txt").is_file())
            commands = [
                "python3 -m venv .venv",
                ". .venv/bin/activate",
                "python -B -S -m framework",
                "python -m pip install -r requirements.txt",
                "python -m pytest",
            ]
            for name in ("AGENTS.md", "README.md"):
                with self.subTest(name=name):
                    guide = (project / name).read_text(encoding="utf-8")
                    self.assertIn("\n".join(commands), guide)

    def test_init_drops_upstream_truth(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "demo"
            source = Path(tmp) / "source"
            copy_project(source)
            for name in ("RESULTS.md", "SHOWCASE.md"):
                (source / name).write_text("upstream only")
            removed = init_project(source, dest, "demo")
            self.assertIn("RESULTS.md", removed)
            self.assertIn("AGENTS.md", removed)
            self.assertIn("SHOWCASE.md", removed)
            self.assertEqual(classify("SHOWCASE.md"), "upstream-only")
            readme = (dest / "README.md").read_text(encoding="utf-8")
            self.assertIn("Built with ckeletin-py", readme)
            for guide in (readme, (dest / "AGENTS.md").read_text(encoding="utf-8")):
                self.assertIn("[project_options]", guide)
                self.assertIn('settings.value("app.region")', guide)
                self.assertIn("Python 3.11 or newer", guide)
                self.assertIn("python -B -S -m framework", guide)
            self.assertIn("https://github.com/peiman/ckeletin-py", readme)
            self.assertNotIn("built with demo", readme.lower())
            self.assertFalse((dest / "SHOWCASE.md").exists())
            self.assertFalse((dest / "RESULTS.md").exists())
            self.assertFalse((dest / "conformance-report.json").exists())
            self.assertTrue((dest / "framework" / "config.py").is_file())
            text = (dest / "ckeletin-project.toml").read_text(encoding="utf-8")
            self.assertIn('role = "derived"', text)
            self.assertIn('name = "demo"', text)
            self.assertEqual(find_agent_violations(dest), [])
            self.assertEqual(find_changelog_violations(dest), [])

    def test_derived_conform_verifies_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "demo"
            init_project(ROOT, dest, "demo")
            code, message = run_conform(dest)
        self.assertEqual(code, 0)
        self.assertIn("verified nothing", message)
        self.assertIn("demo", message)

    def test_derived_release_does_not_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "demo"
            init_project(ROOT, dest, "demo")
            code, message = release_gate(dest)
        self.assertEqual(code, 0)
        self.assertIn("verified nothing", message)
        self.assertIn("release subject: demo", message)

    def test_bad_name_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                init_project(ROOT, Path(tmp) / "demo", "has a space")


if __name__ == "__main__":
    unittest.main()
