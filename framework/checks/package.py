"""Check one static public-to-private boundary in an existing Python package."""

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
        return sorted(expected), graph.find_shortest_chain(public, private, as_packages=True)


def main(args: list[str]) -> int:
    if len(args) != 3:
        print("usage: python -m framework.checks.package DIRECTORY PUBLIC PRIVATE", file=sys.stderr)
        return 2
    try:
        modules, chain = inspect_package(Path.cwd(), *args)
    except (OSError, ValueError, GrimpException) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    print(json.dumps({"modules": modules, "forbidden_chain": chain}))
    return 1 if chain else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
