"""Planted layer violations."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from framework.checks.layers import (
    business_imports,
    entry_is_bootstrap,
    import_contracts,
    layers_present,
    logic_prints,
    stray_packages,
)
from tests.support import ROOT, copy_project


class LayersTest(unittest.TestCase):
    def test_missing_framework_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app" / "commands").mkdir(parents=True)
            (root / "app" / "__main__.py").write_text("from app.commands.dispatch import main\n", encoding="utf-8")
            violations = layers_present(root)
        self.assertEqual(violations, ["framework: infrastructure layer is missing"])

    def test_empty_business_logic_layer_is_valid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app" / "commands").mkdir(parents=True)
            (root / "app" / "__main__.py").write_text("x = 1\n", encoding="utf-8")
            (root / "framework").mkdir()
            self.assertEqual(layers_present(root), [])

    def test_stray_root_file_is_rejected(self) -> None:
        from framework.checks.layers import root_python_files

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scratch.py").write_text("x = 1\n", encoding="utf-8")
            self.assertEqual(
                root_python_files(root),
                ["scratch.py: source file is outside a layer directory"],
            )

    def test_second_package_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app" / "billing").mkdir(parents=True)
            (root / "app" / "logic").mkdir()
            self.assertEqual(
                stray_packages(root),
                ["app/billing: package is outside the designated layers"],
            )

    def test_logic_print_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            logic = root / "app" / "logic"
            logic.mkdir(parents=True)
            (logic / "bad.py").write_text("def run() -> None:\n    print('x')\n", encoding="utf-8")
            self.assertEqual(
                logic_prints(root),
                ["app/logic/bad.py:2: layer writes a stream directly"],
            )

    def test_entry_import_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app").mkdir()
            (root / "app" / "__main__.py").write_text("import argparse\n", encoding="utf-8")
            self.assertTrue(entry_is_bootstrap(root))

    def test_entry_checks_the_function_and_exit_guard(self) -> None:
        source = (ROOT / "app/__main__.py").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app").mkdir()
            path = root / "app/__main__.py"
            path.write_text("# comment\n" + source, encoding="utf-8")
            self.assertEqual(entry_is_bootstrap(root), [])
            for before, after in [
                ("return main()", "tax = 20 * 0.25\n    return main()"),
                ("raise SystemExit", 'mode = int("2")\n    raise SystemExit'),
                ("def entry", "@main()\ndef entry"),
                ("entry())", "entry() + 1)"),
                ("import main", "import main, other"),
                ('if __name__ == "__main__":', "if True:"),
            ]:
                with self.subTest(after=after):
                    path.write_text(source.replace(before, after), encoding="utf-8")
                    self.assertTrue(entry_is_bootstrap(root))

    def test_business_imports_are_checked_between_features(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            feature = root / "app/logic/invoices"
            feature.mkdir(parents=True)
            file = feature / "validate.py"
            file.write_text(
                "from .rules import check\n"
                "import decimal, pathlib\n"
                "from framework import config\n"
                "from .. import customers as other\n"
                "from app.logic.greeting import greet\n"
                "import decimal, requests as client\n"
                "from app import public\n",
                encoding="utf-8",
            )
            self.assertEqual(business_imports(root), [
                "app/logic/invoices/validate.py:4: forbidden business import app.logic.customers",
                "app/logic/invoices/validate.py:5: forbidden business import app.logic.greeting",
                "app/logic/invoices/validate.py:6: forbidden business import requests",
                "app/logic/invoices/validate.py:7: forbidden business import app.public",
            ])

    def test_business_import_from_package_init(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / "app/logic"
            base.mkdir(parents=True)
            (base / "__init__.py").write_text("from .customers import validate\n", encoding="utf-8")
            self.assertEqual(business_imports(root), [
                "app/logic/__init__.py:1: forbidden business import app.logic.customers",
            ])

    def test_misplaced_modules(self) -> None:
        from framework.checks.layers import root_python_files

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("app/extra.py", "tests_extra/sub/module.py", "app/__init__.py",
                         "app/__main__.py", "tests/test_valid.py", "app/public/api.py",
                         ".venv/lib/site.py", "nested/.git", "nested/foreign.py"):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            self.assertEqual(root_python_files(root), [
                "app/extra.py: source file is outside a layer directory",
                "tests_extra/sub/module.py: source file is outside a layer directory",
            ])

    def test_public_cannot_import_commands(self) -> None:
        self._plant("app/public/bad.py", "from .. import commands\n")

    def test_logic_importing_the_command_layer_is_broken(self) -> None:
        self._plant("app/logic/bad.py", "from app.commands.hello import run\n")

    def test_argparse_in_logic_is_broken(self) -> None:
        self._plant("app/logic/bad.py", "import argparse\n")

    def test_framework_importing_logic_is_broken(self) -> None:
        self._plant("framework/bad.py", "import app.logic.greeting\n")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._projection(root, ())
            path = root / "framework/helper.py"
            path.write_text(
                "from importlib import import_module\n"
                "import importlib as lib\n"
                "from importlib import import_module as load\n"
                "import_module('app.logic.greeting')\n"
                "lib.import_module('app.commands')\n"
                "load(name='app.public')\n"
                "def lazy():\n"
                "    return __import__('app.logic')\n",
                encoding="utf-8",
            )
            self.assertEqual(import_contracts(root), [
                "framework/helper.py:4: forbidden framework import app.logic.greeting",
                "framework/helper.py:5: forbidden framework import app.commands",
                "framework/helper.py:6: forbidden framework import app.public",
                "framework/helper.py:8: forbidden framework import app.logic",
            ])
            path.write_text(
                "import importlib\n"
                "importlib.import_module('app.logical')\n"
                "def load(name): return importlib.import_module(name)\n"
                "def import_module(name): return name\n"
                "import_module('app.logic')\n"
                "__import__('app.logic', level=1)\n",
                encoding="utf-8",
            )
            self.assertEqual(import_contracts(root), [])

    def test_shadowed_import_functions_do_not_establish_a_dependency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._projection(root, ())
            (root / "framework/helper.py").write_text(
                "from importlib import import_module as load\n"
                "def read(load): return load('app.public')\n"
                "import importlib\n"
                "importlib = other_loader\n"
                "importlib.import_module('app.logic')\n"
                "def __import__(name): return name\n"
                "__import__('app.commands')\n",
                encoding="utf-8",
            )
            (root / "framework/comprehension.py").write_text(
                "from importlib import import_module\n"
                "[import_module('app.logic') for import_module in codecs]\n",
                encoding="utf-8",
            )
            (root / "framework/alias.py").write_text(
                "from importlib import import_module as load\n"
                "from codecs import lookup as load\n"
                "load('app.logic')\n",
                encoding="utf-8",
            )
            (root / "framework/attribute.py").write_text(
                "import importlib as lib\n"
                "lib.import_module = lookup\n"
                "lib.import_module('app.public')\n",
                encoding="utf-8",
            )
            self.assertEqual(import_contracts(root), [])

    @staticmethod
    def _projection(project: Path, missing: tuple[str, ...]) -> None:
        # Keep the real contracts, but never remove packages from an application's
        # import graph. Custom commands can legitimately depend on those packages.
        for package in ("framework", "app", "app/commands", "app/logic", "app/public"):
            if Path(package).name in missing:
                continue
            directory = project / package
            directory.mkdir(parents=True)
            (directory / "__init__.py").touch()
        (project / "app/__main__.py").touch()
        (project / "framework/output.py").touch()
        shutil.copyfile(ROOT / ".importlinter", project / ".importlinter")

    def test_optional_layers_do_not_disable_other_contracts(self) -> None:
        for missing in (("public",), ("logic",), ("logic", "public")):
            with self.subTest(missing=missing), tempfile.TemporaryDirectory() as tmp:
                project = Path(tmp) / "project"
                self._projection(project, missing)
                config = project / ".importlinter"
                original = config.read_bytes()
                self.assertEqual(import_contracts(project), [])
                (project / "framework/bad.py").write_text("import app.commands\n", encoding="utf-8")
                self.assertIn("BROKEN", import_contracts(project)[0])
                self.assertEqual(config.read_bytes(), original)
                for name in missing:
                    self.assertFalse((project / "app" / name).exists())

    def test_missing_layer_still_referenced_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            self._projection(project, ("public",))
            file = project / "app/commands/bad.py"
            file.write_text("from .. import public as api\n", encoding="utf-8")
            self.assertIn("app/commands/bad.py:1: imports absent layer app.public",
                          import_contracts(project))

    def test_nested_checkout_is_not_scanned(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "proj"
            copy_project(dest)
            nested = dest / "app" / "logic" / "vendor"
            nested.mkdir(parents=True)
            (nested / ".git").mkdir()
            (nested / "bad.py").write_text("import argparse\n", encoding="utf-8")
            self.assertEqual(import_contracts(dest), [])

    def _plant(self, relative: str, text: str) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "proj"
            copy_project(dest)
            # Exercise the same contracts even in a project without example packages.
            for name in ("public", "logic"):
                package = dest / "app" / name
                package.mkdir(exist_ok=True)
                (package / "__init__.py").touch()
            (dest / "app/logic/greeting.py").touch()
            path = dest / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            violations = import_contracts(dest)
        self.assertTrue(violations, relative)
        self.assertIn("BROKEN", violations[0])

    def test_this_tree_imports_are_kept(self) -> None:
        self.assertEqual(import_contracts(ROOT), [])


if __name__ == "__main__":
    unittest.main()
