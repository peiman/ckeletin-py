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


def environment_prefix(project: dict) -> str:
    prefix = project.get("env_prefix", ENV_PREFIX)
    if not isinstance(prefix, str) or not re.fullmatch(r"[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*_", prefix):
        raise KeyError("env_prefix must be an uppercase prefix such as CEDAR_")
    return prefix


def env_name(key: str, prefix: str = ENV_PREFIX) -> str:
    return prefix + key.upper().replace(".", "_")


def _read(path: Path) -> dict:
    if not path.is_file():
        return {}
    return tomllib.loads(path.read_text(encoding="utf-8"))


def project_environment(root: Path) -> set[str]:
    """Names of the settings a test subprocess should isolate."""
    project = _read(root / "ckeletin-project.toml")
    prefix = environment_prefix(project)
    return {env_name(key, prefix) for key in REGISTRY | project_options(project)}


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
    prefix = environment_prefix(project)
    names = {env_name(key, prefix): key for key in REGISTRY}
    for key in options:
        if not re.fullmatch(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)?", key):
            raise KeyError(f"invalid project option: {key}")
        if key in REGISTRY:
            raise KeyError(f"framework option {key} belongs in [defaults]")
        env = env_name(key, prefix)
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


def _audit_defaults(root: Path, project: dict) -> tuple[str | None, str | None]:
    """An invocation from another directory still belongs to the installed CLI."""
    installed = Path(__file__).resolve().parents[1]
    if root == Path.cwd() and root != installed:
        project = _read(installed / "ckeletin-project.toml")
    elif root != installed and not project.get("name"):
        # Standalone, explicitly supplied workspaces keep their relative log.
        return None, None
    name = project.get("name")
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9._-]+", name) or name in (".", ".."):
        name = installed.name or "ckeletin-py"
    return name, _overrides(project, "defaults", REGISTRY).get(KEY_APP_LOG_FILE)


def _state_directory() -> Path:
    variable = "LOCALAPPDATA" if os.name == "nt" else "XDG_STATE_HOME"
    state = Path(os.environ.get(variable, ""))
    if state.is_absolute():
        return state
    return Path.home() / ("AppData/Local" if os.name == "nt" else ".local/state")


@dataclass(frozen=True)
class Settings:
    root: Path
    values: dict[str, str]
    audit_app: str | None = None

    def value(self, key: str) -> str:
        if key not in self.values:
            raise KeyError(f"unknown config key: {key}")
        if key == KEY_APP_LOG_FILE and self.audit_app:
            return str(_state_directory() / self.audit_app / self.values[key])
        return self.values[key]


def load(root: Path, *, output: str | None = None, config_path: Path | None = None) -> Settings:
    """flag > environment > project config file > project default > framework default."""
    root = root.resolve()
    project = _read(root / "ckeletin-project.toml")
    defaults = _overrides(project, "defaults", REGISTRY)
    app, log_file = _audit_defaults(root, project)
    if app:
        # A caller's project file must not redirect this application's audit.
        defaults.pop(KEY_APP_LOG_FILE, None)
        if log_file is not None:
            defaults[KEY_APP_LOG_FILE] = log_file
    values = REGISTRY | defaults | project_options(project)
    options = _overrides(_read(Path(config_path)), "options", values) if config_path is not None else {}
    values.update(options)
    if KEY_APP_LOG_FILE in defaults or KEY_APP_LOG_FILE in options:
        app = None
    return _apply_overrides(root, values, output, app, environment_prefix(project))


def error_settings(root: Path, *, output: str | None) -> Settings:
    """Retain the application identity when an explicit config file fails."""
    root = root.resolve()
    installed = Path(__file__).resolve().parents[1]
    prefix = ENV_PREFIX
    try:
        project = _read(installed / "ckeletin-project.toml")
        prefix = environment_prefix(project)
        app, _ = _audit_defaults(installed, project)
    except (OSError, ValueError, KeyError):
        app = installed.name or "ckeletin-py"
    return _apply_overrides(root, dict(REGISTRY), output, app, prefix)


def _apply_overrides(
    root: Path, values: dict[str, str], output: str | None, app: str | None, prefix: str,
) -> Settings:
    for key in values:
        env = os.environ.get(env_name(key, prefix))
        if env is not None:
            values[key] = env
            if key == KEY_APP_LOG_FILE:
                app = None
    if app is None and root == Path(__file__).resolve().parents[1]:
        # In a CLI, explicit relative paths belong to the caller. Standalone
        # load(other_workspace) keeps its workspace-relative behavior.
        values[KEY_APP_LOG_FILE] = str(Path.cwd() / values[KEY_APP_LOG_FILE])
    if output is not None:
        values[KEY_APP_OUTPUT_FORMAT] = output
    return Settings(root=root, values=values, audit_app=app)
