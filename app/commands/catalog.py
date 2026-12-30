"""Catalog derived from the command list the parser uses."""

from __future__ import annotations

import argparse

from framework.config import Settings
from framework.project import REFERENCE_NAME, read_identity
from framework.output import render

from app.commands.dispatch import build_parser
from app.commands.surface import GLOBAL_FLAGS, Command, Flag, command_list


def _flag(flag: Flag) -> dict:
    payload = {
        "long": flag.long.lstrip("-"),
        "required": flag.required,
        "takes_value": flag.takes_value,
    }
    if flag.short:
        payload["short"] = flag.short
    if flag.description:
        payload["description"] = flag.description
    if flag.choices:
        payload["possible_values"] = list(flag.choices)
    return payload


def _command(command: Command) -> dict:
    result = {
        "name": command.name,
        "description": command.description,
        "flags": [_flag(flag) for flag in command.flags],
        "commands": [],
    }
    if command.positionals:
        result["positional_args"] = []
        for arg in command.positionals:
            item = {"name": arg.name, "required": arg.required}
            if arg.choices:
                item["possible_values"] = list(arg.choices)
            result["positional_args"].append(item)
    return result


def _parser_flags(action):
    short = next((name[1:] for name in action.option_strings if len(name) == 2), None)
    for name in action.option_strings:
        if name.startswith("--"):
            yield _flag(Flag(name, action.required, action.nargs != 0, short, action.help, action.choices or ()))


def _discover(parser, body, path=()):
    # argparse has no public iterator over registered options and subcommands.
    controls = []
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, child in action.choices.items():
                _discover(child, body, (*path, name))
        elif action.option_strings and action.help != argparse.SUPPRESS:
            if isinstance(action, (argparse._HelpAction, argparse._VersionAction)):
                controls.extend(_parser_flags(action))
            elif not path:
                inherited = any(flag.long in action.option_strings for flag in GLOBAL_FLAGS)
                key = "global_flags" if inherited else "root_flags"
                body.setdefault(key, []).extend(_parser_flags(action))
    if controls:
        body.setdefault("parser_exits", []).append(dict(path=list(path), flags=controls, commands=[]))


def payload(name: str = REFERENCE_NAME, *, parser=None) -> dict:
    commands = command_list()
    if parser is None:
        parser = build_parser(name, commands)
    body = {
        "name": name,
        "description": parser.description,
        "global_flags": [],
        "commands": [_command(command) for command in commands],
    }
    _discover(parser, body)
    return body


def run(settings: Settings, ns=None) -> int:
    body = payload(read_identity(settings.root).name or REFERENCE_NAME)
    names = ", ".join(command["name"] for command in body["commands"])
    return render(command="catalog", data=body, text=f"{names}\n", settings=settings)
