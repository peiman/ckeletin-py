"""Framework keys and per-project options are combined once per load."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from framework import require_python

require_python()

import tomllib

KEY_APP_MESSAGE = "app.message"
KEY_APP_OUTPUT_FORMAT = "app.output_format"
KEY_APP_LOG_FILE = "app.log_file"

REGISTRY: dict[str, str] = {
    KEY_APP_MESSAGE: "hello",
    KEY_APP_OUTPUT_FORMAT: "text",
    KEY_APP_LOG_FILE: "logs/app.log",
}

ENV_PREFIX = "CKELETIN_"
_CONTROL_VARIABLES = {"CKELETIN_NO_UPDATE_NOTICE", "CKELETIN_REQUIRE_REFERENCE", "CKELETIN_COVERAGE_CHILD"}


def get(key: str) -> str:
    """Return the framework default. Unknown names fail."""
    try:
        return REGISTRY[key]
    except KeyError:
        raise KeyError(f"unknown config key: {key}") from None


def env_name(key: str) -> str:
    return ENV_PREFIX + key.upper().replace(".", "_")


def _read(path: Path) -> dict:
    if not path.is_file():
        return {}
    return tomllib.loads(path.read_text(encoding="utf-8"))


def _table(document: dict, table: str) -> dict[str, str]:
    """Accept quoted or dotted keys, without silently overwriting aliases."""
    raw = document.get(table, {})
    if not isinstance(raw, dict):
        raise KeyError(f"[{table}] must be a table")
    flat: dict[str, str] = {}
    for key, value in raw.items():
        if table == "project_options" and value == {}:
            raise KeyError(f"[{table}] values must be scalars: {key}")
        entries = value.items() if isinstance(value, dict) else [(None, value)]
        for child, item in entries:
            name = key if child is None else f"{key}.{child}"
            if name in flat:
                raise KeyError(f"duplicate config key: {name}")
            if isinstance(item, dict) or (table == "project_options" and isinstance(item, list)):
                raise KeyError(f"[{table}] values must be scalars: {name}")
            flat[name] = str(item)
    return flat


def project_options(project: dict) -> dict[str, str]:
    """Return only the option defaults declared by this project."""
    options = _table(project, "project_options")
    names = {env_name(key): key for key in REGISTRY}
    for key in options:
        if not re.fullmatch(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)?", key):
            raise KeyError(f"invalid project option: {key}")
        if key in REGISTRY:
            raise KeyError(f"framework option {key} belongs in [defaults]")
        env = env_name(key)
        if env in _CONTROL_VARIABLES:
            raise KeyError(f"{env} is reserved for the framework")
        if env in names:
            raise KeyError(f"{key} and {names[env]} both use {env}")
        names[env] = key
    return options


def _overrides(document: dict, table: str, known: dict[str, str]) -> dict[str, str]:
    values = _table(document, table)
    unknown = sorted(values.keys() - known.keys())
    if unknown:
        raise KeyError(f"unknown config key: {unknown[0]}")
    return values


@dataclass(frozen=True)
class Settings:
    root: Path
    values: dict[str, str]

    def value(self, key: str) -> str:
        if key not in self.values:
            raise KeyError(f"unknown config key: {key}")
        return self.values[key]


def load(root: Path, *, output: str | None = None, config_path: Path | None = None) -> Settings:
    """flag > environment > project config file > project default > framework default."""
    root = root.resolve()
    project = _read(root / "ckeletin-project.toml")
    values = REGISTRY | _overrides(project, "defaults", REGISTRY)
    values.update(project_options(project))
    if config_path is not None:
        values.update(_overrides(_read(Path(config_path)), "options", values))
    return _apply_overrides(root, values, output)


def error_settings(root: Path, *, output: str | None) -> Settings:
    """Use known overrides without re-reading a file that failed to load."""
    return _apply_overrides(root.resolve(), dict(REGISTRY), output)


def _apply_overrides(root: Path, values: dict[str, str], output: str | None) -> Settings:
    for key in values:
        env = os.environ.get(env_name(key))
        if env is not None:
            values[key] = env
    if output is not None:
        values[KEY_APP_OUTPUT_FORMAT] = output
    return Settings(root=root, values=values)
