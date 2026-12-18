"""Tree walks do not enter a nested checkout."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

from framework.checks.layers import stray_packages
from framework.checks.gate import coverage_failures
from framework.checks.config_keys import find_raw_config_gets
from framework.checks.thin_commands import find_fat_commands
from framework.walk import python_files


def _fat(lines: int) -> str:
    body = lines - 2
    rows = ["def run() -> int:"]
    rows.extend(f"    value = {i}" for i in range(body))
    rows.append("    return value")
    return "\n".join(rows) + "\n"


class WalkTest(unittest.TestCase):
    def test_coverage_collects_only_owned_sources_and_tests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".coveragerc").write_text("[run]\nsource = app\n")
            nested = root / "app" / "other"
            nested.mkdir(parents=True)
            (nested / ".git").mkdir()
            (nested / "__init__.py").write_text("invalid module!\n")
            (nested / "test_bad.py").write_text("invalid test!\n")
            (root / "app/__init__.py").write_text("answer = 42\n")
            test = root / "test_app.py"
            test.write_text("import app\ndef test_owned(): assert app.answer == 42\n")
            self.assertEqual(coverage_failures(root), [])
            test.write_text("import app\ndef test_owned(): assert app.answer == 0\n")
            self.assertIn("test_owned", " ".join(coverage_failures(root)))

    @unittest.skipIf(os.name == "nt", "POSIX virtualenv layout")
    def test_project_relative_tools_survive_filtered_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".venv").symlink_to(sys.prefix, target_is_directory=True)
            (root / "nested/.git").mkdir(parents=True)
            (root / ".coveragerc").write_text("[run]\nsource = sample\n")
            (root / "sample.py").write_text("value = 1\n")
            (root / "test_tool.py").write_text(
                "import sample, sys\nfrom pathlib import Path\n"
                "def test_tool(): assert Path('.venv').samefile(sys.prefix)\n"
            )
            self.assertEqual(coverage_failures(root), [])

    def test_only_project_sources_are_walked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".git").mkdir()
            app = root / "app"
            for marker, text in {
                "other/.git": "gitdir: ../metadata",
                "logic/copied/.git/HEAD": "ref: refs/heads/main",
                "logic/external/pyproject.toml": '[project]\nname = "external"',
                "logic/owned/pyproject.toml": "[tool.ruff]",
            }.items():
                path = app / marker
                path.parent.mkdir(parents=True)
                path.write_text(text)
                directory = path.parent.parent if path.name == "HEAD" else path.parent
                (directory / "sample.py").write_text('get("app.message")\n')
            owned = app / "logic/owned/sample.py"
            self.assertEqual(python_files(root, "app"), [owned])
            self.assertEqual(python_files(root, "app/logic/external"), [])
            self.assertEqual(stray_packages(root), [])
            self.assertEqual(len(find_raw_config_gets(root)), 1)

    def test_nested_git_is_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nested = root / "app" / "vendor"
            nested.mkdir(parents=True)
            (nested / ".git").mkdir()
            (nested / "evil.py").write_text('get("app.message")\n', encoding="utf-8")
            (root / "app" / "ok.py").write_text("value = 1\n", encoding="utf-8")
            files = python_files(root, "app")
            self.assertTrue(all("vendor" not in path.parts for path in files))
            self.assertEqual(find_raw_config_gets(root), [])

    def test_raw_key_outside_the_nested_checkout_still_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nested = root / "app" / "vendor"
            nested.mkdir(parents=True)
            (nested / ".git").mkdir()
            (nested / "evil.py").write_text('get("app.message")\n', encoding="utf-8")
            (root / "app" / "bad.py").write_text('get("app.message")\n', encoding="utf-8")
            self.assertEqual(
                find_raw_config_gets(root),
                ["app/bad.py:1: config get uses a raw string 'app.message'"],
            )

    def test_fat_command_inside_a_nested_checkout_is_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nested = root / "app" / "commands" / "vendor"
            nested.mkdir(parents=True)
            (nested / ".git").mkdir()
            (nested / "hello.py").write_text(_fat(36), encoding="utf-8")
            (root / "app" / "commands" / "ok.py").write_text("def run() -> int:\n    return 0\n", encoding="utf-8")
            self.assertEqual(find_fat_commands(root), [])


if __name__ == "__main__":
    unittest.main()
