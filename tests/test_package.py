"""One independently selected boundary in an existing package."""

import json
import os
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest

from framework.checks.package import inspect_package


class PackageTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.relative = "tools/src/toolbox"
        self.package = self.root / self.relative
        self.package.mkdir(parents=True)
        (self.root / "tools/pyproject.toml").write_text('[project]\nname = "toolbox"\n')
        (self.package / "__init__.py").write_text("raise RuntimeError('must never execute')\n")
        (self.package / "engine.py").write_text("from . import api\n")
        (self.package / "api.py").touch()

    def inspect(self):
        return inspect_package(self.root, self.relative, "toolbox.api", "toolbox.engine")

    def test_only_owned_modules_and_real_dependencies(self):
        for name, marker in (("linked", ".git"), ("project", "pyproject.toml"), ("venv", "pyvenv.cfg")):
            child = self.package / name
            child.mkdir()
            (child / marker).write_text('[project]\nname = "other"\n')
            (child / "broken.py").write_text("def error(\n")
        api = self.package / "api.py"
        api.write_text("from . import bridge\n")
        bridge = self.package / "bridge.py"
        bridge.write_text("# import toolbox.engine\n")
        modules, chain = self.inspect()
        self.assertEqual(modules, ["toolbox", "toolbox.api", "toolbox.bridge", "toolbox.engine"])
        self.assertIsNone(chain)
        bridge.write_text("from . import engine as local\n")
        self.assertEqual(self.inspect()[1], ("toolbox.api", "toolbox.bridge", "toolbox.engine"))
        api.write_text("import toolbox.engine\n")
        self.assertEqual(self.inspect()[1], ("toolbox.api", "toolbox.engine"))
        api.write_text("")
        self.assertIsNone(self.inspect()[1])

    def test_cannot_select_an_independent_checkout_or_escape(self):
        for path in ("../tools/src/toolbox", str(self.package), ".", "missing", "tools/../tools/src/toolbox"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                inspect_package(self.root, path, "toolbox.api", "toolbox.engine")
        (self.root / "alias").symlink_to(self.package, target_is_directory=True)
        with self.assertRaises(ValueError):
            inspect_package(self.root, "alias", "alias.api", "alias.engine")
        (self.root / "tools/.git").touch()
        with self.assertRaises(ValueError):
            self.inspect()

    def test_missing_or_overlapping_endpoints_cannot_pass(self):
        for name in ("toolbox.unknown", "other.engine", "toolbox", "toolbox.api"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                inspect_package(self.root, self.relative, "toolbox.api", name)
        (self.package / "engine.py").unlink()
        with self.assertRaises(ValueError):
            self.inspect()

    def test_unaccounted_source_cannot_pass(self):
        (self.package / "api").mkdir()
        (self.package / "api/__init__.py").touch()
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.inspect()

    def check(self, *args):
        result = subprocess.run(
            [sys.executable, "-B", "-P", "-m", "framework.checks.package", self.relative,
             "toolbox.api", "toolbox.engine", *args],
            env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])},
            cwd=self.root, capture_output=True, text=True, timeout=30,
        )
        return result.returncode, json.loads(result.stdout)

    def test_declared_layout_and_import_path_are_independent(self):
        (self.package / "api.py").unlink()
        surface = self.package / "api"
        surface.mkdir()
        (surface / "__init__.py").touch()
        (surface / "read.py").write_text("from .. import bridge\n")
        bridge = self.package / "bridge.py"
        bridge.touch()
        layout = ("--layout", "api", "bridge.py", "engine.py")
        code, data = self.check(*layout)
        self.assertEqual(code, 0, data)
        self.assertEqual(data["directory"], self.relative)
        self.assertEqual(data["public"], "toolbox.api")
        self.assertEqual(data["private"], "toolbox.engine")
        self.assertEqual(data["layout"], {"required": list(layout[1:]), "unexpected": [], "missing": []})
        extra = self.package / "api_extra"
        extra.mkdir()
        (extra / "__init__.py").touch()
        self.assertIsNone(self.check()[1]["layout"])
        code, data = self.check(*layout)
        self.assertEqual(code, 1, data)
        self.assertEqual(data["layout"]["unexpected"], ["api_extra"])
        self.assertIsNone(data["forbidden_chain"])
        bridge.write_text("from . import engine\n")
        code, data = self.check(*layout)
        self.assertEqual(code, 1, data)
        self.assertEqual(data["layout"]["unexpected"], ["api_extra"])
        self.assertEqual(data["forbidden_chain"], ["toolbox.api.read", "toolbox.bridge", "toolbox.engine"])
        (extra / ".git").touch()
        bridge.write_text("")
        self.assertEqual(self.check(*layout)[0], 0)
        bridge.unlink()
        code, data = self.check(*layout)
        self.assertEqual(code, 2, data)
        self.assertEqual(data["layout"]["missing"], ["bridge.py"])
        self.assertIn("bridge.py", data["error"])
        bridge.touch()
        self.assertEqual(self.check(*layout)[0], 0)

    def test_layout_cannot_expand_the_package_or_hide_missing_sources(self):
        for names in ((), ("..",), ("api.py", "api.py"), ("__init__.py",), ("engine/*",)):
            with self.subTest(names=names):
                code, data = self.check("--layout", *names)
                self.assertEqual(code, 2)
                self.assertIn("error", data)
        code, data = self.check("--layout", "api", "engine.py")
        self.assertEqual(code, 2)
        self.assertEqual(data["layout"]["missing"], ["api"])
        self.assertEqual(data["layout"]["unexpected"], ["api.py"])

    def test_command_distinguishes_bad_input_from_a_forbidden_import(self):
        # The installed application has its own runtime with no developer tools.
        # The documented external invocation must use the tool checkout.
        (self.root / "framework").mkdir()
        (self.root / "framework/__init__.py").write_text("raise RuntimeError('wrong framework')\n")

        api = self.package / "api.py"
        api.write_text("invalid(\n")
        code, data = self.check()
        self.assertEqual(code, 2)
        self.assertIn("error", data)
        api.write_text("import toolbox.engine\n")
        code, data = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(data["forbidden_chain"], ["toolbox.api", "toolbox.engine"])
        api.write_text("")
        code, data = self.check()
        self.assertEqual(code, 0)
        self.assertIsNone(data["forbidden_chain"])
