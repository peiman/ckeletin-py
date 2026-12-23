"""Compare emitted commands and flags with the live parser at each path."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from app.commands.catalog import _flag, payload
from app.commands.dispatch import build_parser
from app.commands.surface import Flag, command_list
from tests.support import ROOT, run


class CatalogTest(unittest.TestCase):
    def assert_catalog_paths(self, parser: argparse.ArgumentParser, node: dict, *, root=True) -> None:
        # The root owns global options. Child parsers own their local options.
        for action in parser._actions:
            if isinstance(action, argparse._HelpAction) or action.help == argparse.SUPPRESS:
                continue
            long = next((name[2:] for name in action.option_strings if name.startswith("--")), None)
            if long is None:
                continue
            path = f"{parser.prog} --{long}"
            flags = node.get("global_flags" if root else "flags")
            self.assertIsInstance(flags, list, path)
            matches = [flag for flag in flags if flag.get("long") == long]
            self.assertEqual(len(matches), 1, f"{path}: missing or duplicate flag")
            self.assertIs(matches[0].get("required"), action.required, f"{path}: required")
            self.assertIs(matches[0].get("takes_value"), action.nargs != 0, f"{path}: takes_value")


        # argparse exposes no public iterator over registered subparsers.
        children = {
            name: child
            for action in parser._actions
            if isinstance(action, argparse._SubParsersAction)
            for name, child in action.choices.items()
        }
        self.assertCountEqual(
            [item["name"] for item in node["commands"]], children.keys(), f"catalog commands under {parser.prog}"
        )
        for item in node["commands"]:
            self.assert_catalog_paths(children[item["name"]], item, root=False)

    def test_catalog_matches_the_command_list(self) -> None:
        result = run([sys.executable, "-m", "app", "--output", "json", "catalog"], ROOT)
        self.assertEqual(result.returncode, 0, result.stderr)
        envelope = json.loads(result.stdout)
        self.assertEqual(envelope["status"], "success")
        self.assertEqual(envelope["command"], "catalog")
        self.assert_catalog_paths(build_parser("demo", command_list()), envelope["data"])

        body = payload()
        self.assertEqual([item["name"] for item in body["commands"]], [item.name for item in command_list()])
        proc = run([sys.executable, "-m", "app", "--help"], ROOT)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for command in command_list():
            self.assertIn(command.name, proc.stdout)
        for flag in body["global_flags"]:
            self.assertCountEqual(["long", "required", "takes_value", "description"], flag.keys())

    def test_missing_catalog_command_is_rejected(self) -> None:
        parser = build_parser("demo", command_list())
        body = payload()
        body["commands"] = [c for c in body["commands"] if c["name"] != "catalog"]
        with self.assertRaisesRegex(AssertionError, "'catalog'"):
            self.assert_catalog_paths(parser, body)
        self.assert_catalog_paths(parser, payload())

    def test_catalog_flag_belongs_to_its_command(self) -> None:
        parser = argparse.ArgumentParser(prog="demo")
        parents = parser.add_subparsers()
        body = {"global_flags": [], "commands": []}
        flag = {"long": "label", "required": True, "takes_value": True}
        for name in ("customer", "invoice"):
            child = parents.add_parser(name).add_subparsers().add_parser("validate")
            child.add_argument("--label", required=True)
            child.add_argument("--secret", help=argparse.SUPPRESS)
            leaf = {"name": "validate", "commands": [], "flags": [flag.copy()]}
            body["commands"].append({"name": name, "commands": [leaf], "flags": []})
        self.assert_catalog_paths(parser, body)
        for flags in ([], [flag, flag], [dict(flag, required=False)], [dict(flag, takes_value=False)]):
            leaf["flags"] = flags
            with self.assertRaisesRegex(AssertionError, "invoice validate --label"):
                self.assert_catalog_paths(parser, body)
        leaf["flags"] = [flag]
        self.assert_catalog_paths(parser, body)

    def test_optional_fields_are_omitted(self) -> None:
        update = next(item for item in payload()["commands"] if item["name"] == "update")
        dry = next(flag for flag in update["flags"] if flag["long"] == "dry-run")
        self.assertNotIn("description", _flag(Flag("--quiet", False, False)))
        self.assertIn("without testing", dry["description"])
        self.assertNotIn("short", dry)
        self.assertFalse(dry["takes_value"])
        self.assertEqual(update["commands"], [])

    def test_update_stop_has_machine_readable_details(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proc = run([sys.executable, "-m", "app", "--output", "json", "update", "--upstream", tmp, "--dry-run"], ROOT)
        self.assertNotEqual(proc.returncode, 0)
        body = json.loads(proc.stdout)
        self.assertIsNone(body["data"])
        self.assertEqual(body["error"]["code"], "update_stopped")
        details = body["error"]["details"]
        self.assertTrue(details["stopped"])
        self.assertFalse(details["kept"])
        self.assertFalse(details["discarded"])
        self.assertEqual(details["before"], (ROOT / "framework" / "VERSION").read_text().strip())
        self.assertEqual(details["after"], details["before"])

    def test_every_command_has_json(self) -> None:
        env = os.environ.copy()
        env["CKELETIN_COVERAGE_CHILD"] = "1"
        for command in command_list():
            if command.name == "update":
                with tempfile.TemporaryDirectory() as tmp:
                    proc = run(
                        [sys.executable, "-m", "app", "--output", "json", "update", "--upstream", tmp],
                        Path(tmp),
                        {**env, "PYTHONPATH": str(ROOT)},
                    )
            else:
                proc = run(
                    [sys.executable, "-m", "app", "--output", "json", command.name],
                    ROOT,
                    env,
                )
            self.assertEqual(proc.returncode, 1 if command.name == "update" else 0, command.name + "\n" + proc.stdout + proc.stderr)
            body = json.loads(proc.stdout)
            self.assertEqual(body["command"], command.name)
            self.assertIn("data", body)
            self.assertIn("error", body)
            self.assertIn(body["status"], {"success", "error"})


if __name__ == "__main__":
    unittest.main()
