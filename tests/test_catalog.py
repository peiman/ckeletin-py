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
from app.commands.surface import Command, Flag, command_list
from tests.support import ROOT, run


class CatalogTest(unittest.TestCase):
    def assert_flags(self, owner, actions, flags):
        self.assertIsInstance(flags, list, owner)
        names = [name[2:] for action in actions for name in action.option_strings if name.startswith("--")]
        self.assertCountEqual([flag["long"] for flag in flags], names, owner)
        for action in actions:
            for option in action.option_strings:
                if not option.startswith("--"):
                    continue
                here = f"{owner} {option}"
                flag = next(item for item in flags if item["long"] == option[2:])
                self.assertIs(flag["required"], action.required, here)
                self.assertIs(flag["takes_value"], action.nargs != 0, here)
                short = next((name[1:] for name in action.option_strings if len(name) == 2), None)
                self.assertEqual(flag.get("short"), short, here)
                self.assertEqual(flag.get("description"), action.help, here)
                self.assertEqual(flag.get("possible_values"), list(action.choices) if action.choices else None, here)

    def assert_catalog_paths(self, parser: argparse.ArgumentParser, node: dict) -> None:
        # Match the serialized catalog against the parser, including inherited
        # options on each child. Never build the expected rows with catalog.py.
        exits = {tuple(row["path"]): row for row in node.get("parser_exits", [])}
        self.assertEqual(len(exits), len(node.get("parser_exits", [])), "duplicate exit path")

        def visit(current, entry, path):
            options, controls, children, positionals = [], [], {}, []
            if current.description:
                self.assertEqual(entry["description"], current.description, current.prog)
            for action in current._actions:
                if isinstance(action, argparse._SubParsersAction):
                    children.update(action.choices)
                elif action.help == argparse.SUPPRESS:
                    continue
                elif not action.option_strings:
                    positional = {"name": action.dest, "required": action.required}
                    if action.choices:
                        positional["possible_values"] = list(action.choices)
                    positionals.append(positional)
                else:
                    if isinstance(action, (argparse._HelpAction, argparse._VersionAction)):
                        controls.append(action)
                    else:
                        options.append(action)
            self.assertEqual(entry.get("positional_args", []), positionals, current.prog)
            if controls:
                self.assertIn(path, exits)
                row = exits.pop(path)
                self.assertEqual(row["commands"], [])
                self.assert_flags(current.prog, controls, row["flags"])
            flags = node["global_flags"] + (entry["flags"] if path else entry.get("root_flags", []))
            self.assert_flags(current.prog, options, flags)
            self.assertCountEqual([item["name"] for item in entry["commands"]], children.keys(), current.prog)
            for item in entry["commands"]:
                name = item["name"]
                visit(children[name], item, (*path, name))

        visit(parser, node, ())
        self.assertFalse(exits, "invented parser exit")

    def test_parser_exits_and_dispatched_version(self):
        for args in (["--help"], ["hello", "--help"], ["hello", "-h"]):
            result = run([sys.executable, "-m", "app", "--output", "json", *args], ROOT)
            self.assertEqual(result.returncode, 0)
            self.assertIn("usage:", result.stdout)
        for args in (["--version"], ["hello", "--version"]):
            result = run([sys.executable, "-m", "app", *args], ROOT)
            self.assertEqual(result.returncode, 2)
        result = run([sys.executable, "-m", "app", "--output", "json", "version"], ROOT)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["command"], "version")

    def test_global_flags_work_before_and_after_without_erasing_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "message.toml"
            config.write_text('[options]\napp.message = "from config"\n')
            for args in (
                ["--output", "json", "--config", str(config), "hello"],
                ["hello", "--output", "json", "--config", str(config)],
                ["--output", "text", "--config", "missing.toml", "hello", "--output", "json", "--config", str(config)],
            ):
                proc = run([sys.executable, "-m", "app", *args], ROOT)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(json.loads(proc.stdout)["data"]["message"], "from config")

    def test_parser_only_option_and_restoration(self):
        parser = build_parser("demo", command_list())
        before = payload("demo")
        parser.add_argument("--test-region", help="Root selection", choices=("north", "south"))
        self.assertEqual(parser.parse_args(["--test-region", "north", "hello"]).test_region, "north")
        with self.assertRaises(SystemExit) as caught:
            parser.parse_args(["hello", "--test-region", "north"])
        self.assertEqual(caught.exception.code, 2)
        body = payload("demo", parser=parser)
        self.assert_catalog_paths(parser, body)
        added = body["root_flags"].pop()
        self.assertEqual(added["long"], "test-region")
        self.assertEqual(body["root_flags"], before.get("root_flags", []))
        self.assertEqual(payload("demo"), before)
        body["global_flags"].append(added)
        with self.assertRaises(AssertionError):
            self.assert_catalog_paths(parser, body)

    def test_reject_invented_flags_and_parser_exits(self):
        parser = build_parser("demo", command_list())
        for field in ("global_flags", "flags", "parser_exits", "root_flags"):
            body = payload()
            if field == "parser_exits":
                body[field].append({"path": ["imaginary"], "flags": [], "commands": []})
            else:
                owner = body["commands"][0] if field == "flags" else body
                owner.setdefault(field, []).append({"long": "imaginary", "takes_value": False, "required": False})
            with self.subTest(field=field), self.assertRaises(AssertionError):
                self.assert_catalog_paths(parser, body)
        body = payload()
        body["parser_exits"].pop()
        with self.assertRaises(AssertionError):
            self.assert_catalog_paths(parser, body)
        body = payload()
        body["commands"].append({"name": "imaginary", "flags": [], "commands": []})
        with self.assertRaisesRegex(AssertionError, "imaginary"):
            self.assert_catalog_paths(parser, body)

    def test_required_switch_matches_parser(self):
        command = Command("inspect", "Inspect data", lambda *_: 0, flags=(
            Flag("--confirm", True, False, short="c"),
            Flag("--mode", False, True, choices=("one", "two")),
        ))
        parser = build_parser("demo", (command,))
        with self.assertRaises(SystemExit):
            parser.parse_args(["inspect"])
        self.assertTrue(parser.parse_args(["inspect", "--confirm"]).confirm)
        args = parser.parse_args(["inspect", "-c", "--mode", "two"])
        self.assertEqual((args.confirm, args.mode), (True, "two"))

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
            self.assertTrue({"long", "required", "takes_value", "description"} <= flag.keys())

    def test_missing_catalog_command_is_rejected(self) -> None:
        parser = build_parser("demo", command_list())
        body = payload()
        body["commands"] = [c for c in body["commands"] if c["name"] != "catalog"]
        with self.assertRaisesRegex(AssertionError, "'catalog'"):
            self.assert_catalog_paths(parser, body)
        self.assert_catalog_paths(parser, payload())

    def test_catalog_flag_belongs_to_its_command(self) -> None:
        parser = argparse.ArgumentParser(prog="demo", add_help=False)
        parents = parser.add_subparsers()
        body = {"global_flags": [], "commands": []}
        flag = {"long": "label", "required": True, "takes_value": True}
        for name in ("customer", "invoice"):
            child = parents.add_parser(name, add_help=False).add_subparsers().add_parser("validate", add_help=False)
            child.add_argument("--label", required=True)
            child.add_argument("--secret", help=argparse.SUPPRESS)
            leaf = {"name": "validate", "commands": [], "flags": [flag.copy()]}
            body["commands"].append({"name": name, "commands": [leaf], "flags": []})
        self.assert_catalog_paths(parser, body)
        for flags in ([], [flag, flag], [dict(flag, required=False)], [dict(flag, takes_value=False)]):
            leaf["flags"] = flags
            with self.assertRaisesRegex(AssertionError, "invoice validate"):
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
