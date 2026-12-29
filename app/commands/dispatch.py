"""Parse argv and call the command. argparse stays in this module."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from framework import require_python


def add_positionals(parser, command):
    for arg in command.positionals:
        parser.add_argument(arg.name, nargs=None if arg.required else "?", choices=arg.choices or None)


def build_parser(name, commands):
    parser = argparse.ArgumentParser(prog=name)
    parser.add_argument("--output", choices=("text", "json"))
    parser.add_argument("--config")
    sub = parser.add_subparsers(dest="command")
    for command in commands:
        command_parser = sub.add_parser(command.name, help=command.description)
        add_positionals(command_parser, command)
        for flag in command.flags:
            dest = flag.long.lstrip("-").replace("-", "_")
            if flag.takes_value:
                command_parser.add_argument(flag.long, dest=dest, required=flag.required, help=flag.description)
            else:
                command_parser.add_argument(flag.long, dest=dest, action="store_true", help=flag.description)
    return parser


def main(argv: list[str] | None = None, *, root: Path | None = None) -> int:
    require_python(cli=True)
    import tomllib
    from framework.config import error_settings, load
    from framework.project import REFERENCE_NAME, read_identity
    from framework.output import render

    from app.commands.surface import command_list

    # Project metadata follows the loaded app. Explicit paths stay caller-relative.
    root = Path(__file__).resolve().parents[2] if root is None else root.resolve()
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        name = read_identity(root).name or REFERENCE_NAME
    except (OSError, tomllib.TOMLDecodeError):
        name = REFERENCE_NAME
    commands = command_list()
    parser = build_parser(name, commands)
    if not argv:
        argv = ["hello"]
    namespace = parser.parse_args(argv)
    if namespace.command is None:
        parser.error("a command is required")
    config_path = Path(namespace.config) if namespace.config else None
    try:
        settings = load(root, output=namespace.output, config_path=config_path)
    except (KeyError, OSError, tomllib.TOMLDecodeError) as exc:
        message = exc.args[0] if exc.args else "invalid configuration"
        fallback = error_settings(root, output=namespace.output)
        path = getattr(namespace, "_command_path", namespace.command)
        render(command=path, data=None, text="", settings=fallback, error=("config", str(message)))
        return 2
    chosen = next(command for command in commands if command.name == namespace.command)
    return chosen.run(settings, namespace)
