"""Config precedence and unknown keys."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from framework.config import KEY_APP_MESSAGE, KEY_APP_OUTPUT_FORMAT, load
from framework.scaffold import init_project
from framework.update import replace_framework
from tests.support import ROOT, run, temporary_env


class ConfigTest(unittest.TestCase):
    def test_project_prefix_is_exclusive(self):
        with tempfile.TemporaryDirectory() as tmp, temporary_env(
            CKELETIN_APP_MESSAGE="shared", CEDAR_APP_MESSAGE="cedar", LILAC_APP_MESSAGE="lilac",
            CKELETIN_APP_REGION="shared", CEDAR_APP_REGION="south", LILAC_APP_REGION=None,
        ):
            root = Path(tmp)
            config = root / "ckeletin-project.toml"
            for prefix, message, region in (("CEDAR_", "cedar", "south"), ("LILAC_", "lilac", "north")):
                config.write_text(f'env_prefix = "{prefix}"\n[project_options]\napp.region = "north"\n')
                settings = load(root)
                self.assertEqual(settings.value(KEY_APP_MESSAGE), message)
                self.assertEqual(settings.value("app.region"), region)
            for invalid in ('""', '"BAD NAME_"', '"LOWER"', '"lower_"', '1'):
                config.write_text(f'env_prefix = {invalid}\n')
                with self.assertRaisesRegex(KeyError, "env_prefix"):
                    load(root)

    def test_precedence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ckeletin-project.toml").write_text(
                '[defaults]\n"app.message" = "from-project"\n',
                encoding="utf-8",
            )
            config = root / "opt.toml"
            config.write_text('[options]\n"app.message" = "from-file"\n', encoding="utf-8")
            self.assertEqual(load(root).value(KEY_APP_MESSAGE), "from-project")
            self.assertEqual(load(root, config_path=config).value(KEY_APP_MESSAGE), "from-file")
            with temporary_env(CKELETIN_APP_MESSAGE="from-env"):
                chosen = load(root, config_path=config)
                self.assertEqual(chosen.value(KEY_APP_MESSAGE), "from-env")
                flagged = load(root, output="json", config_path=config)
                self.assertEqual(flagged.value(KEY_APP_OUTPUT_FORMAT), "json")

    def test_project_options_are_local_and_accept_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, temporary_env(CKELETIN_APP_REGION=None):
            root = Path(tmp)
            (root / "ckeletin-project.toml").write_text(
                '[project_options]\napp.region = "north"\n', encoding="utf-8"
            )
            config = root / "opt.toml"
            config.write_text('[options]\n"app.region" = "south"\n', encoding="utf-8")
            self.assertEqual(load(root).value("app.region"), "north")
            self.assertEqual(load(root, config_path=config).value("app.region"), "south")
            with temporary_env(CKELETIN_APP_REGION="west"):
                self.assertEqual(load(root, config_path=config).value("app.region"), "west")
            with self.assertRaisesRegex(KeyError, "unknown config key: app.region"):
                load(root / "other").value("app.region")
            config.write_text('[options]\napp.regoin = "east"\n', encoding="utf-8")
            with self.assertRaisesRegex(KeyError, "unknown config key: app.regoin"):
                load(root, config_path=config)

    def test_ambiguous_or_invalid_project_options_fail(self) -> None:
        cases = [
            ('app.message = "shadow"', "app.message"),
            ('app.log_file = "shadow"', "app.log_file"),
            ('app.output_format = "json"', "app.output_format"),
            ('app.region = "a"\n"app.region" = "b"', "app.region"),
            ('app.region = "a"\napp_region = "b"', "CKELETIN_APP_REGION"),
            ('"bad key" = "a"', "bad key"),
            ('app.region = ["a"]', "scalar"),
            ('app = {}', "scalar"),
            ('no.update_notice = 1', "CKELETIN_NO_UPDATE_NOTICE"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for entry, reason in cases:
                with self.subTest(entry=entry), self.assertRaisesRegex(KeyError, reason):
                    (root / "ckeletin-project.toml").write_text(
                        f"[project_options]\n{entry}\n", encoding="utf-8"
                    )
                    load(root)

    def test_unknown_project_default_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "demo"
            init_project(ROOT, root, "demo")
            (root / "ckeletin-project.toml").write_text(
                '[defaults]\n"nope" = "x"\n',
                encoding="utf-8",
            )
            with self.assertRaises(KeyError) as caught:
                load(root)
        self.assertIn("unknown config key: nope", str(caught.exception))

    def test_unknown_config_file_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "opt.toml"
            config.write_text('[options]\n"nope" = "x"\n', encoding="utf-8")
            with self.assertRaises(KeyError):
                load(root, config_path=config)

    def test_dotted_key_is_the_registry_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ckeletin-project.toml").write_text(
                "[defaults]\napp.message = \"dotted\"\n",
                encoding="utf-8",
            )
            self.assertEqual(load(root).value(KEY_APP_MESSAGE), "dotted")

    def test_cli_unknown_key_exits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "demo"
            init_project(ROOT, root, "demo")
            (root / "ckeletin-project.toml").write_text(
                '[defaults]\n"nope" = "x"\n',
                encoding="utf-8",
            )
            env = dict(**{key: value for key, value in __import__("os").environ.items()})
            env["PYTHONPATH"] = str(root)
            proc = run([sys.executable, "-m", "app", "--output", "text", "hello"], Path(tmp), env)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("unknown config key: nope", proc.stderr)

    def test_project_default_survives_replacement(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "project"
            upstream = root / "upstream"
            (project / "framework").mkdir(parents=True)
            (project / "app").mkdir()
            (project / "framework" / "marker.py").write_text("old\n", encoding="utf-8")
            (upstream).mkdir()
            (upstream / "marker.py").write_text("new\n", encoding="utf-8")
            defaults = '[defaults]\n"app.message" = "kept"\n'
            (project / "ckeletin-project.toml").write_text(defaults, encoding="utf-8")
            code = replace_framework(project, upstream, quiet=True)
            self.assertEqual(code, 0)
            self.assertEqual((project / "ckeletin-project.toml").read_text(encoding="utf-8"), defaults)
            self.assertEqual((project / "framework" / "marker.py").read_text(encoding="utf-8"), "new\n")


if __name__ == "__main__":
    unittest.main()
