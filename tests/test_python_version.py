"""Run directly under the older interpreter too, before installing dependencies."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def invoke(*args, cwd=ROOT):
    return subprocess.run(
        [sys.executable, "-B", "-S", *args], cwd=cwd, text=True, capture_output=True, timeout=30
    )


class PythonVersionTest(unittest.TestCase):
    def test_preflight_without_dependencies(self):
        result = invoke("-m", "framework")
        if sys.version_info >= (3, 11):
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Python 3.11", result.stdout)
            self.assertEqual(result.stderr, "")
        else:
            self.assert_refused(result)

    def assert_refused(self, result):
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("requires Python 3.11 or newer", result.stderr)
        self.assertIn(f"{sys.version_info.major}.{sys.version_info.minor}", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    @unittest.skipIf(sys.version_info >= (3, 11), "run separately on Python 3.10")
    def test_commands_refuse_before_creating_or_replacing_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            local = root / "consumer/framework"
            local.mkdir(parents=True)
            marker = local / "owned.txt"
            marker.write_bytes(b"keep")
            for args in (
                ("app", "--help"),
                ("framework.release",),
                ("framework.conform",),
                ("framework.checks.layers",),
                ("framework.checks.config_keys",),
                ("framework.checks.thin_commands",),
                ("framework.scaffold", root / "demo"),
                ("framework.update", local.parent, ROOT / "framework"),
                ("framework.checks.package", root, "demo.api", "demo.engine"),
            ):
                with self.subTest(command=args[0]):
                    self.assert_refused(invoke("-m", *args))
                    self.assertEqual(set(root.rglob("*")), {local.parent, local, marker})
                    self.assertEqual(marker.read_bytes(), b"keep")

    def test_runtime_imports_never_terminate_the_consumer(self):
        for module in ("config", "project", "output", "buildinfo", "update"):
            with self.subTest(module=module):
                script = (
                    f"try:\n    import framework.{module}\n"
                    "except ImportError as exc:\n    print(exc)\n"
                    "print('consumer continued')"
                )
                result = invoke("-c", script)
                self.assertEqual(result.returncode, 0, result.stderr)
                if sys.version_info < (3, 11):
                    self.assertIn("requires Python 3.11 or newer", result.stdout)
                else:
                    self.assertEqual(result.stdout, "consumer continued\n")
                self.assertTrue(result.stdout.endswith("consumer continued\n"))


if __name__ == "__main__":
    unittest.main()
