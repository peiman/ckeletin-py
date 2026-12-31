"""Layer checks: designated directories, import contracts, and no direct writes."""

from __future__ import annotations

import ast
from configparser import ConfigParser
from importlib.util import resolve_name
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from framework import require_python

require_python(cli=__name__ == "__main__")

from framework.walk import SKIP, boundary, ignore_nested, needs_copy, python_files

ALLOWED_APP_PACKAGES = {"commands", "logic", "public"}


def _lint_bin() -> str | None:
    # Do not resolve the interpreter: a venv python is often a symlink into
    # Homebrew, and the console script lives next to the symlink.
    for parent in (Path(sys.executable).parent, Path(sys.executable).resolve().parent):
        candidate = parent / "lint-imports"
        if candidate.is_file():
            return str(candidate)
    return shutil.which("lint-imports")


def root_python_files(root: Path) -> list[str]:
    """Check loose modules and trees outside the scaffold's source roots."""
    outside = [
        path.name for path in root.iterdir()
        if path.is_dir() and path.name not in SKIP | {"app", "framework", "tests", "logs", "htmlcov"}
        and not (path / "pyvenv.cfg").is_file()
    ]
    misplaced = list(root.glob("*.py")) + python_files(root, *outside)
    misplaced.extend(
        path for path in (root / "app").glob("*.py")
        if path.name not in {"__init__.py", "__main__.py"}
    )
    return [
        f"{path.relative_to(root).as_posix()}: source file is outside a layer directory"
        for path in sorted(misplaced)
    ]


def layers_present(root: Path) -> list[str]:
    """Entry, command, and infrastructure must exist. Logic and public may be empty."""
    missing = []
    if not (root / "app" / "__main__.py").is_file():
        missing.append("app/__main__.py: entry layer is missing")
    if not (root / "app" / "commands").is_dir():
        missing.append("app/commands: command layer is missing")
    if not (root / "framework").is_dir():
        missing.append("framework: infrastructure layer is missing")
    return missing


def stray_packages(root: Path) -> list[str]:
    """Business logic is one package, app.logic. A sibling package is rejected."""
    app = root / "app"
    if not app.is_dir():
        return ["app: application tree is missing"]
    violations = []
    for path in sorted(app.iterdir()):
        if not path.is_dir() or path.name in SKIP or boundary(path):
            continue
        if path.name not in ALLOWED_APP_PACKAGES:
            violations.append(f"app/{path.name}: package is outside the designated layers")
    return violations


def _imports(node: ast.Import | ast.ImportFrom, package: str) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    target = "." * node.level + (node.module or "")
    try:
        module = resolve_name(target, package)
    except ImportError:
        return [target]  # Invalid relative import beyond the package root.
    if module in {"app", "app.logic"}:
        return [f"{module}.{alias.name}" for alias in node.names]
    return [module]


def business_imports(root: Path) -> list[str]:
    """Each immediate child of app.logic owns one feature, including its submodules."""
    violations = []
    for path in python_files(root, "app/logic"):
        relative = path.relative_to(root)
        package = ".".join(relative.parent.parts)
        feature = relative.with_suffix("").parts[2]
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            for name in _imports(node, package):
                top = name.partition(".")[0]
                if top in sys.stdlib_module_names or top == "framework":
                    continue
                if feature != "__init__" and name.split(".")[:3] == ["app", "logic", feature]:
                    continue
                violations.append(f"{relative.as_posix()}:{node.lineno}: forbidden business import {name}")
    return violations


_BOOTSTRAP = ast.parse("""
from app.commands.dispatch import main

def entry() -> int:
    return main()

if __name__ == "__main__":
    raise SystemExit(entry())
""")


def entry_is_bootstrap(root: Path) -> list[str]:
    """Compare the entire scaffold entry, including function and guard bodies."""
    path = root / "app" / "__main__.py"
    if not path.is_file():
        return ["app/__main__.py: entry is missing"]
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    if ast.get_docstring(tree) is not None:
        tree.body.pop(0)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            if ast.get_docstring(node) is not None:
                node.body.pop(0)
            if node.returns is None:
                node.returns = ast.Name(id="int", ctx=ast.Load())
    if ast.dump(tree) != ast.dump(_BOOTSTRAP):
        return ["app/__main__.py: ARCH-006 expects entry() to return dispatch.main() "
                "and the __main__ guard to raise SystemExit(entry())"]
    return []


def _writes_stream(node: ast.Call) -> bool:
    func = node.func
    if isinstance(func, ast.Name) and func.id == "print":
        return True
    if not isinstance(func, ast.Attribute) or func.attr not in {"write", "writelines"}:
        return False
    value = func.value
    if isinstance(value, ast.Name) and value.id in {"stdout", "stderr"}:
        return True
    return isinstance(value, ast.Attribute) and value.attr in {"stdout", "stderr"}


def direct_writes(root: Path) -> list[str]:
    violations = []
    files = python_files(root, "app/logic", "app/public", "app/commands")
    entry = root / "app" / "__main__.py"
    if entry.is_file():
        files.append(entry)
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        rel = path.relative_to(root).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and _writes_stream(node):
                violations.append(f"{rel}:{node.lineno}: layer writes a stream directly")
    return violations


def logic_prints(root: Path) -> list[str]:
    """Kept for the business-logic half of the stream rule."""
    return [item for item in direct_writes(root) if item.startswith("app/logic/")]


def _copy_without_nested(root: Path) -> Path:
    dest = Path(tempfile.mkdtemp(prefix="ckeletin-lint-"))

    for item in (".importlinter", "app", "framework"):
        src = root / item
        if not src.exists() or boundary(src):
            continue
        target = dest / item
        if src.is_dir():
            shutil.copytree(src, target, ignore=ignore_nested)
        else:
            shutil.copy2(src, target)
    return dest


def _absent_layers(root: Path) -> set[str]:
    return {
        f"app.{name}" for name in ("logic", "public")
        if not python_files(root, f"app/{name}")
        and not (root / "app" / f"{name}.py").is_file()
    }


def _missing_imports(root: Path, absent: set[str]) -> list[str]:
    errors = []
    for path in python_files(root, "app", "framework"):
        relative = path.relative_to(root)
        package = ".".join(relative.parent.parts)
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for name in _imports(node, package):
                    layer = ".".join(name.split(".")[:2])
                    if layer in absent:
                        errors.append(f"{relative.as_posix()}:{node.lineno}: imports absent layer {layer}")
    return errors


def _project_contracts(copy: Path, absent: set[str]) -> None:
    """Remove absent optional endpoints only in the disposable lint tree."""
    path = copy / ".importlinter"
    if not absent or not path.is_file():
        return
    config = ConfigParser(interpolation=None)
    config.read(path, encoding="utf-8")
    for section in config.sections():
        contract = config[section]
        if not section.startswith("importlinter:contract:") or contract.get("type") != "forbidden":
            continue
        for key in ("source_modules", "forbidden_modules"):
            modules = contract.get(key, "").split()
            if absent.isdisjoint(modules):
                continue
            remaining = [name for name in modules if name not in absent]
            if not remaining:
                config.remove_section(section)
                break
            contract[key] = "\n".join(remaining)
    with path.open("w", encoding="utf-8") as stream:
        config.write(stream)


def _import_loaders(tree: ast.Module) -> set[str]:
    """Suppress a name across the file if any scope could bind it to another object."""
    loaders = {"__import__"}
    shadowed = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                module = alias.name if alias.asname else alias.name.partition(".")[0]
                name = alias.asname or module
                if name == "*":
                    return set()
                if isinstance(node, ast.Import) and module == "importlib":
                    loaders.add(f"{name}.import_module")
                elif (isinstance(node, ast.ImportFrom) and not node.level
                      and node.module == "importlib" and alias.name == "import_module"):
                    loaders.add(name)
                else:
                    shadowed.add(name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            shadowed.add(node.id)
        elif (isinstance(node, ast.Attribute) and node.attr == "import_module"
              and isinstance(node.ctx, (ast.Store, ast.Del)) and isinstance(node.value, ast.Name)):
            shadowed.add(node.value.id)
        elif isinstance(node, ast.arg):
            shadowed.add(node.arg)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef,
                               ast.ExceptHandler, ast.MatchAs, ast.MatchStar)):
            shadowed.add(node.name)
        elif isinstance(node, ast.MatchMapping):
            shadowed.add(node.rest)
    return {name for name in loaders if name.partition(".")[0] not in shadowed}


def _literal_framework_imports(root: Path) -> list[str]:
    errors = []
    for path in python_files(root, "framework"):
        source = path.read_text(encoding="utf-8")
        if "import_module" not in source and "__import__" not in source:
            continue
        tree = ast.parse(source, filename=str(path))
        loaders = _import_loaders(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if isinstance(node.func, ast.Name) and node.func.id == "__import__":
                level = node.args[4] if len(node.args) > 4 else next(
                    (kw.value for kw in node.keywords if kw.arg == "level"), None)
                if level is not None and not (isinstance(level, ast.Constant) and level.value == 0):
                    continue
            arg = node.args[0] if node.args else next(
                (kw.value for kw in node.keywords if kw.arg == "name"), None)
            if not isinstance(arg, ast.Constant) or not isinstance(arg.value, str):
                continue
            top, _, rest = arg.value.partition(".")
            if top != "app" or rest.partition(".")[0] not in ALLOWED_APP_PACKAGES:
                continue
            if ast.unparse(node.func) in loaders:
                rel = path.relative_to(root).as_posix()
                errors.append(f"{rel}:{node.lineno}: forbidden framework import {arg.value}")
    return errors


def import_contracts(root: Path) -> list[str]:
    binary = _lint_bin()
    if binary is None:
        return ["lint-imports is not installed"]
    target = root
    cleanup: Path | None = None
    if needs_copy(root) or _absent_layers(root):
        target = _copy_without_nested(root)
        cleanup = target
    try:
        if cleanup is not None:
            absent = _absent_layers(target)
            if absent and (errors := _missing_imports(target, absent)):
                return errors
            _project_contracts(target, absent)
        result = subprocess.run(
            [binary],
            cwd=target,
            capture_output=True,
            text=True,
            check=False,
        )
    finally:
        if cleanup is not None:
            shutil.rmtree(cleanup, ignore_errors=True)
    if result.returncode == 0:
        return _literal_framework_imports(root)
    return [result.stdout.strip() or result.stderr.strip() or "import contract broken"]


def find_layer_violations(root: Path) -> list[str]:
    return (
        layers_present(root)
        + root_python_files(root)
        + stray_packages(root)
        + business_imports(root)
        + entry_is_bootstrap(root)
        + direct_writes(root)
        + import_contracts(root)
    )
