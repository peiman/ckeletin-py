"""Copy a derived project without the reference implementation's own truth."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

from framework import PYTHON_REQUIREMENT, require_python

require_python(cli=__name__ == "__main__")

from framework.update import IMPORTED

SKIP_DIRS = {".git", ".venv", "__pycache__", "logs", "htmlcov"}

FRESH_CHANGELOG = """# Changelog

The format is based on Keep a Changelog, and this project adheres to Semantic Versioning.

## [Unreleased]

- Derived project.

[Unreleased]: https://example.com/compare/unreleased
"""


def classify(relative: str) -> str:
    """framework-owned, consumer-owned, generated-evidence, or upstream-only."""
    rel = relative.replace("\\", "/")
    if rel in {"conformance-report.json", "ENFORCEMENT.md"}:
        return "generated-evidence"
    if rel in {"RESULTS.md", "README.md", "CHANGELOG.md", "AGENTS.md", "SHOWCASE.md"}:
        return "upstream-only"
    if rel.startswith("framework/"):
        return "framework-owned"
    if rel.startswith("app/") or rel.startswith("tests/") or rel in {
        "ckeletin-project.toml",
        "VERSION",
        "LICENSE",
        "CLAUDE.md",
        ".importlinter",
        ".coveragerc",
        ".gitignore",
        "requirements.txt",
    }:
        return "consumer-owned"
    return "upstream-only"


FIRST_RUN = f"""Use {PYTHON_REQUIREMENT}. From the project root in a POSIX shell, run each
command in order. If the version check fails, recreate the environment with
a supported interpreter before installing dependencies.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -B -S -m framework
python -m pip install -r requirements.txt
python -m pytest
```"""


UPDATE_GUIDE = """## Update the framework

Start with a clean Git working tree. For a new project, initialize Git and
commit the generated files, including `.ckeletin-imported`. Replace `PATH`
with a local ckeletin-py checkout containing both the recorded revision
and the target. Use the target's full commit ID for `REVISION`. Two commits
can have the same version.

Inspect the changes, check compatibility in a temporary copy, then apply
the same revision. Stop if a step fails.

```sh
python -m app update --upstream PATH --ref REVISION --dry-run
python -m app update --upstream PATH --ref REVISION --check
python -m app update --upstream PATH --ref REVISION
```

Run `python -m app check` and review the diff. The updater leaves `app/`
alone. If the checks pass, commit `framework/` and `.ckeletin-imported` together.
An uncommitted import record blocks the next preview."""


def _agents(name: str) -> str:
    return f"""# {name}

## Purpose

This is a Python CLI. Application code is `app/`. The replaceable framework lives in `framework/`.

## Directory

- `app/__main__.py` is the entry.
- `app/commands/` is the command layer.
- `app/logic/` is business logic and returns data.
- `framework/` is infrastructure.

## Commands

{FIRST_RUN}

- Build with `python -m compileall -q app framework`.
- List commands with `python -m app catalog`. Register commands in `command_list()` in `app/commands/surface.py`.
- Check with `python -m app check`.

{UPDATE_GUIDE}

## Conventions

- Declare application settings in `[project_options]` in `ckeletin-project.toml`. For example, add `app.region = "north"` and read `settings.value("app.region")` in the command.
- Use `[defaults]` to override existing framework keys. Keep `framework/config.py` unchanged.
- To isolate settings, add `env_prefix = "CEDAR_"` above all tables. Replace `CKELETIN_` with your prefix for settings only.
- Business logic does not print.
- Look for `{name}/logs/app.log` under the user state directory. Set `CKELETIN_APP_LOG_FILE` for an explicit path.

## Troubleshooting

- If pytest is missing, activate the environment and repeat the install and test commands above.
- `python -m app conform` verifies nothing in a derived project and says so.
- `CKELETIN_NO_UPDATE_NOTICE=1` turns the update notice off. `CI=true` skips it too.
"""


def init_project(source: Path, dest: Path, name: str) -> list[str]:
    """Copy source into dest. Drop reference-only truth and mark the project derived."""
    if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
        raise ValueError("project name must be a single token")
    source, dest = source.resolve(), dest.resolve()
    if source in dest.parents or dest == source:
        raise ValueError("choose a destination outside the source checkout")
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
        raise ValueError("destination must be empty")
    removed: list[str] = []
    for path in sorted(source.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(source).as_posix()
        if any(part in SKIP_DIRS for part in Path(rel).parts):
            continue
        if classify(rel) in {"upstream-only", "generated-evidence"}:
            removed.append(rel)
            continue
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    (dest / "ckeletin-project.toml").write_text(
        f'role = "derived"\nname = "{name}"\n\n[defaults]\n',
        encoding="utf-8",
    )
    (dest / "AGENTS.md").write_text(_agents(name), encoding="utf-8")
    (dest / "CHANGELOG.md").write_text(FRESH_CHANGELOG, encoding="utf-8")
    (dest / "README.md").write_text(
        f"# {name}\n\nApplication code lives in `app/`. The framework lives in `framework/`.\n\n"
        f"{FIRST_RUN}\n\n"
        f"{UPDATE_GUIDE}\n\n"
        "## Add an application setting\n\n"
        "Add this table to `ckeletin-project.toml` and read `settings.value(\"app.region\")` in a command. "
        "Use `[defaults]` for existing framework keys. Updates replace `framework/config.py`.\n\n"
        '```toml\n[project_options]\napp.region = "north"\n```\n\n'
        "To isolate settings, add `env_prefix = \"CEDAR_\"` above all tables in `ckeletin-project.toml`. "
        "Use a different prefix for each app. It replaces `CKELETIN_` for settings such as "
        "`CEDAR_APP_REGION` and `CEDAR_APP_LOG_FILE`. Framework controls keep their names.\n\n"
        "## Audit log\n\n"
        f"Look for `{name}/logs/app.log` under `$XDG_STATE_HOME` (default `~/.local/state`) "
        "or `%LOCALAPPDATA%` on Windows. Set `CKELETIN_APP_LOG_FILE` to choose another path. "
        "If logging fails after output, verify the result before retrying.\n\n"
        "[![Built with ckeletin-py](https://raw.githubusercontent.com/peiman/ckeletin-py/main/logo/built-with-ckeletin-py.svg)](https://github.com/peiman/ckeletin-py)\n\n"
        "This credit can be removed.\n",
        encoding="utf-8",
    )
    (dest / "CLAUDE.md").write_text(
        "# Claude Code\n\nProject rules live in [AGENTS.md](AGENTS.md).\n",
        encoding="utf-8",
    )
    # A source checkout may have no release tag. Record the exact revision.
    if (source / ".git").exists():
        revision = subprocess.run(
            ["git", "-C", str(source), "rev-parse", "--verify", "HEAD"],
            text=True, capture_output=True, check=False,
        )
        if revision.returncode == 0:
            with (dest / IMPORTED).open("x", encoding="utf-8") as pin:
                pin.write(revision.stdout)
    elif (source / IMPORTED).is_file():
        shutil.copyfile(source / IMPORTED, dest / IMPORTED)
    return removed


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m framework.scaffold DESTINATION", file=sys.stderr)
        return 2
    dest = Path(argv[0]).resolve()
    try:
        init_project(Path(__file__).resolve().parents[1], dest, dest.name)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"Created {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
