"""The catalog describes the same positional arguments argparse consumes."""

import unittest

from app.commands.catalog import _command
from app.commands.dispatch import build_parser
from app.commands.hello import run
from app.commands.surface import Command, Positional


class PositionalsTest(unittest.TestCase):
    def test_parser_and_catalog_preserve_order_and_requiredness(self):
        command = Command("inspect", "Read a record", run, positionals=(
            Positional("id"), Positional("format", required=False, choices=("long", "short")),
        ))
        parser = build_parser("demo", (command,))
        self.assertEqual(_command(command)["positional_args"], [
            {"name": "id", "required": True},
            {"name": "format", "required": False, "possible_values": ["long", "short"]},
        ])
        self.assertIsNone(parser.parse_args(["inspect", "123"]).format)
        args = parser.parse_args(["inspect", "123", "short"])
        self.assertEqual((args.id, args.format), ("123", "short"))
        for argv in (["inspect"], ["inspect", "123", "bad"], ["inspect", "123", "short", "extra"]):
            with self.subTest(argv=argv), self.assertRaises(SystemExit) as caught:
                parser.parse_args(argv)
            self.assertEqual(caught.exception.code, 2)

    def test_omit_unknown_positionals(self):
        self.assertNotIn("positional_args", _command(Command("hello", "Print", run)))
