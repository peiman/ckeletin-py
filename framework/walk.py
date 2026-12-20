"""Walk project sources, pruning independent checkouts before descent."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from framework import require_python

require_python()

import tomllib

SKIP = {"__pycache__", ".git", ".venv", ".pytest_cache"}


def nested_project(path: Path) -> bool:
    """Recognize Git directories and gitfiles, virtualenvs and Python projects."""
    if (path / ".git").exists() or (path / "pyvenv.cfg").is_file():
        return True
    manifest = path / "pyproject.toml"
    if not manifest.is_file() or manifest.is_symlink():
        return False
    try:
        with manifest.open("rb") as stream:
            config = tomllib.load(stream)
    except tomllib.TOMLDecodeError:
        # A broken tool configuration must not exempt owned sources.
        return False
    return any(isinstance(config.get(key), dict) for key in ("project", "build-system"))


def boundary(path: Path) -> bool:
    return path.is_symlink() or (path.is_dir() and nested_project(path))


def _walk(base: Path) -> Iterator[tuple[Path, bool]]:
    for path in base.iterdir():
        if path.name in SKIP:
            continue
        if boundary(path):
            yield path, True
        elif path.is_dir():
            yield from _walk(path)
        elif path.suffix == ".py":
            yield path, False


def needs_copy(root: Path) -> bool:
    """External tools have their own walkers. Give them only owned files."""
    return any(excluded for _, excluded in _walk(root))


def ignore_nested(directory: str, names: list[str]) -> list[str]:
    return [name for name in names if name in SKIP or boundary(Path(directory) / name)]


def python_files(root: Path, *relative: str) -> list[Path]:
    """Check all ancestors too when a scan starts inside a source tree."""
    found: list[Path] = []
    for name in relative:
        base = root
        for part in Path(name).parts:
            base /= part
            if part in SKIP or boundary(base) or not base.is_dir():
                break
        else:
            found.extend(sorted(path for path, excluded in _walk(base) if not excluded))
    return found
