"""Check a static import boundary and optional layout in one existing package."""

from __future__ import annotations

from importlib.util import find_spec
import json
from pathlib import Path
import shutil
import sys
import tempfile

from framework import require_python

require_python(cli=__name__ == "__main__")

import grimp
from grimp.exceptions import GrimpException

from framework.walk import SKIP, python_files


def _select(root: Path, relative: str) -> Path:
    """An explicit selection can cross a Python manifest, never a checkout."""
    path = Path(relative)
    if path.anchor or ".." in path.parts or not path.name.isidentifier():
        raise ValueError(f"expected a relative package directory: {relative}")
    for part in path.parts:
        root /= part
        if (part in SKIP or root.is_symlink() or not root.is_dir()
                or (sys.version_info >= (3, 12) and root.is_junction())
                or (root / ".git").exists() or (root / "pyvenv.cfg").exists()):
            raise ValueError(f"missing or independent package path: {root}")
    return root


def _copy_modules(package: Path, target: Path) -> set[str]:
    """Inventory the owned files independently of the graph builder."""
    modules = set()
    for path in python_files(package, "."):
        relative = path.relative_to(package.parent)
        parts = relative.with_suffix("").parts
        if parts[-1] == "__init__":
            parts = parts[:-1]
        name = ".".join(parts)
        if not all(part.isidentifier() for part in parts) or name in modules:
            raise ValueError(f"invalid or duplicate module: {relative}")
        modules.add(name)
        dest = target / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
    return modules


def inspect_package(
    root: Path, relative: str, public: str, private: str,
) -> tuple[list[str], tuple[str, ...] | None]:
    """Return the checked inventory and one forbidden path, including indirect imports."""
    modules, chain, _ = _inspect(root, relative, public, private)
    return modules, chain


def _inspect(
    root: Path, relative: str, public: str, private: str,
) -> tuple[list[str], tuple[str, ...] | None, set[str]]:
    package = _select(root, relative)
    with tempfile.TemporaryDirectory() as work:
        target = Path(work)
        expected = _copy_modules(package, target)
        entry = target / package.name / "__init__.py"
        if not entry.is_file():
            raise ValueError(f"missing owned package initializer: {relative}/__init__.py")
        if public not in expected or private not in expected:
            raise ValueError(f"both endpoints must be owned modules: {public}, {private}")
        if (public == private or public.startswith(private + ".") or private.startswith(public + ".")):
            raise ValueError("public and private modules must be disjoint")
        sys.path.insert(0, work)
        try:
            spec = find_spec(package.name)
            if not spec or spec.origin != str(entry):
                raise ValueError(f"package resolves outside the selected source: {relative}")
            graph = grimp.build_graph(package.name, cache_dir=None)
        finally:
            sys.path.remove(work)
        if graph.modules != expected:
            raise ValueError(f"module inventory mismatch: {sorted(expected ^ graph.modules)}")
        # Only the inventoried sources were copied. A directory contributes
        # its exact name, while a loose file retains its .py extension.
        locations = {path.name for path in entry.parent.iterdir() if path != entry}
        chain = graph.find_shortest_chain(public, private, as_packages=True)
        return sorted(expected), chain, locations


def _required(names: list[str]) -> set[str]:
    required = set(names)
    if not names or len(required) != len(names):
        raise ValueError("--layout needs one or more distinct locations")
    for name in names:
        if name == "__init__.py" or not name.removesuffix(".py").isidentifier():
            raise ValueError(f"expected a direct directory name or .py filename: {name}")
    return required


def main(args: list[str]) -> int:
    if len(args) < 3 or (len(args) > 3 and args[3] != "--layout"):
        print("usage: python -m framework.checks.package DIRECTORY PUBLIC PRIVATE [--layout NAME ...]",
              file=sys.stderr)
        return 2
    directory, public, private = args[:3]
    try:
        required = _required(args[4:]) if len(args) > 3 else None
        modules, chain, actual = _inspect(Path.cwd(), directory, public, private)
    except (OSError, ValueError, GrimpException) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    result = {
        "directory": directory, "public": public, "private": private,
        "modules": modules, "forbidden_chain": chain, "layout": None,
    }
    code = 1 if chain else 0
    if required is not None:
        missing = sorted(required - actual)
        unexpected = sorted(actual - required)
        result["layout"] = {"required": sorted(required), "missing": missing, "unexpected": unexpected}
        if missing:
            result["error"] = "missing declared sources: " + ", ".join(missing)
            code = 2
        elif unexpected:
            code = 1
    print(json.dumps(result))
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
