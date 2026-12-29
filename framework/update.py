"""Replace the framework tree. Application files stay byte for byte.

The names in REWRITTEN_NAMES are rewritten so the tree belongs to the derived
project. They are not a local difference. The set is empty: this framework
does not rewrite paths.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from framework import require_python

require_python(cli=__name__ == "__main__")

import tomllib

from framework.config import ENV_PREFIX, environment_prefix, project_options
from framework.project import is_reference

REWRITTEN_NAMES: frozenset[str] = frozenset()
IMPORTED = ".ckeletin-imported"
# Immutable file set. A changed set needs its own record format so that an
# older installation can still be compared with exactly what it imported.
_RUNTIME_PREFIX = "runtime-v1:"
_RUNTIME_FILES = ("VERSION", "__init__.py", "buildinfo.py", "config.py", "output.py", "project.py")


def recorded_revision(record: str) -> str | None:
    """Only a full commit ID identifies the import. Tags can move."""
    revision = record.removeprefix(_RUNTIME_PREFIX)
    return revision if re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", revision) else None


def _files(root: Path) -> dict[str, bytes]:
    if not root.is_dir():
        return {}
    found: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        if ".git" in path.parts:
            continue
        found[path.relative_to(root).as_posix()] = path.read_bytes()
    return found


@dataclass(frozen=True)
class _Gate:
    module: str
    args: list[str]
    cwd: str = "project"


@dataclass(frozen=True)
class _Preview:
    source: str
    gates: list[_Gate]
    inputs: list[str]
    repository_inputs: list[str]
    project_keys: tuple[str, ...]
    prefix: str
    installation: str = ""


def _gate(entry: dict) -> _Gate:
    module, args, cwd = entry.get("module"), entry.get("args", []), entry.get("cwd", "project")
    if (not isinstance(module, str) or not all(part.isidentifier() for part in module.split("."))
            or not isinstance(args, list) or not all(isinstance(arg, str) and "\0" not in arg for arg in args)
            or cwd not in ("project", "repository")):
        raise ValueError("invalid module, args or cwd")
    return _Gate(module, args, cwd)


def _inputs(names: list, reserved: set[str]) -> list[str]:
    if not isinstance(names, list):
        raise ValueError("inputs must be a list of top-level names")
    for name in names:
        if (not isinstance(name, str) or not name or name.startswith(".")
                or any(char in name for char in "/\\:\0") or name.casefold() in reserved):
            raise ValueError(f"invalid or repeated preview input: {name!r}")
        reserved.add(name.casefold())
    return names


def _consumer(project: Path) -> _Preview:
    """Read the consumer's gates and their working inputs, never the candidate's."""
    config = project / "ckeletin-project.toml"
    settings = tomllib.loads(config.read_text(encoding="utf-8")) if config.is_file() else {}
    try:
        keys = tuple(project_options(settings))
        prefix = environment_prefix(settings)
    except KeyError as exc:
        raise ValueError(exc.args[0]) from exc
    entry = settings.get("compatibility")
    if entry is None:
        default = _Gate("app", ["--output", "json", "catalog"])
        return _Preview("app", [default] if (project / "app/__main__.py").is_file() else [], [], [], keys, prefix)

    allowed = {"source", "module", "args", "inputs", "gates", "repository_inputs", "installation"}
    if not isinstance(entry, dict) or set(entry) - allowed:
        raise ValueError("unexpected compatibility settings")
    source = entry.get("source")
    if not isinstance(source, str) or not source.isidentifier() or source.casefold() in ("framework", "__pycache__"):
        raise ValueError("invalid source")
    gates = [_gate(entry)]
    extra = entry.get("gates", [])
    if not isinstance(extra, list):
        raise ValueError("expected a list of gates")
    for gate in extra:
        if not isinstance(gate, dict) or set(gate) - {"module", "args", "cwd"}:
            raise ValueError("unexpected gate settings")
        gates.append(_gate(gate))
    inputs = _inputs(entry.get("inputs", []), {
        source.casefold(), "framework", "version", "ckeletin-project.toml", "__pycache__",
    })
    siblings = _inputs(entry.get("repository_inputs", []), {project.name.casefold(), "__pycache__"})
    if siblings and not any(gate.cwd == "repository" for gate in gates):
        raise ValueError("repository_inputs require a repository gate")
    installation = entry.get("installation", "")
    if "installation" in entry and installation not in ("runtime", "full"):
        raise ValueError("installation must be runtime or full")
    return _Preview(source, gates, inputs, siblings, keys, prefix, installation)


def _copy_input(path: Path, dest: Path) -> None:
    """Copy only ordinary files and directories, without following links."""
    linked = path.is_symlink() or (sys.version_info >= (3, 12) and path.is_junction())
    if linked or path.name.casefold() == ".git":
        raise ValueError(f"linked or nested repository input: {path}")
    if path.is_file():
        shutil.copyfile(path, dest)
        if sys.platform != "win32":
            # A gate may select helpers by execute permission. Omit special mode bits.
            dest.chmod(path.stat().st_mode & 0o777)
    elif path.is_dir():
        dest.mkdir()
        for child in path.iterdir():
            _copy_input(child, dest / child.name)
    else:
        raise ValueError(f"missing or unsupported preview input: {path}")


def replace_framework(
    project: Path, upstream: Path, *, quiet: bool = False, revision: str | None = None
) -> int:
    project = project.resolve()
    upstream = upstream.resolve()
    dest = project / "framework"
    try:
        plan = _consumer(project)
        if revision is None:
            pin = project / IMPORTED
            if plan.installation or (pin.is_file() and pin.read_text(encoding="utf-8").startswith(_RUNTIME_PREFIX)):
                raise ValueError("use perform for a managed installation")
        source = plan.source
    except (OSError, ValueError) as error:
        print(f"invalid compatibility settings: {error}", file=sys.stderr)
        return 1
    app = project / source
    if not dest.is_dir():
        print("framework tree is missing", file=sys.stderr)
        return 1
    if not upstream.is_dir():
        print("upstream framework is missing", file=sys.stderr)
        return 1
    if dest == upstream or dest in upstream.parents or upstream in dest.parents:
        print("upstream must be a separate framework tree", file=sys.stderr)
        return 1
    if app == upstream or app in upstream.parents or upstream in app.parents:
        print("upstream must be a separate framework tree", file=sys.stderr)
        return 1

    before = _files(app)
    # Use a unique directory on the same filesystem for atomic renames.
    # If rollback itself ever fails, leave the original in backup for recovery.
    staging = Path(tempfile.mkdtemp(prefix=".ckeletin-update-", dir=project))
    tmp, backup = staging / "next", staging / "previous"
    try:
        shutil.copytree(
            upstream, tmp, symlinks=True,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        pin = staging / "revision"
        if revision is not None:
            pin.write_text(revision + "\n", encoding="utf-8")
        dest.rename(backup)
        try:
            tmp.rename(dest)
            if revision is not None:
                pin.replace(project / IMPORTED)
        except BaseException:
            if dest.exists():
                dest.rename(tmp)
            backup.rename(dest)
            raise
        shutil.rmtree(backup)
    finally:
        if not backup.exists():
            shutil.rmtree(staging)

    after = _files(app)
    if before != after:
        print("update changed application files", file=sys.stderr)
        return 1
    if not quiet:
        print(f"framework replaced; application files unchanged: {len(before)}")
    return 0


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def framework_status(project: Path) -> str | None:
    """Porcelain status, or None when git cannot be read."""
    result = _git(project, "status", "--porcelain", "--", "framework")
    if result.returncode != 0:
        return None
    return result.stdout


def tree_diff(local: Path, upstream: Path, ignore: frozenset[str] = REWRITTEN_NAMES) -> str:
    local_files = _files(local)
    upstream_files = _files(upstream)
    lines: list[str] = []
    names = sorted(set(local_files) | set(upstream_files))
    for name in names:
        if name in ignore:
            continue
        if local_files.get(name) != upstream_files.get(name):
            lines.append(name)
    return "\n".join(lines)


def _version_of(tree: Path) -> str:
    path = tree / "VERSION"
    if not path.is_file():
        return "unknown"
    return path.read_text(encoding="utf-8").strip() or "unknown"


def _extract(repo: Path, ref: str, dest: Path) -> str | None:
    runtime = ref.startswith(_RUNTIME_PREFIX)
    paths = ["framework"]
    if runtime:
        ref = ref.removeprefix(_RUNTIME_PREFIX)
        if not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", ref):
            return "invalid runtime revision"
        paths = [f"framework/{name}" for name in _RUNTIME_FILES]
    raw = subprocess.run(
        ["git", "-C", str(repo), "archive", ref, *paths],
        capture_output=True,
        check=False,
    )
    if raw.returncode != 0:
        detail = raw.stderr.decode(errors="replace").strip() or f"cannot read {ref}"
        return f"cannot extract runtime: {detail}" if runtime else detail
    dest.mkdir(parents=True)
    untar = subprocess.run(
        ["tar", "-x", "-C", str(dest)],
        input=raw.stdout,
        capture_output=True,
        check=False,
    )
    if untar.returncode != 0 or not (dest / "framework").is_dir():
        return "upstream framework tree is missing"
    if runtime:
        tree = dest / "framework"
        if (tree.is_symlink() or {p.name for p in tree.iterdir()} != set(_RUNTIME_FILES)
                or any(p.is_symlink() or not p.is_file() for p in tree.iterdir())):
            return "invalid runtime file set"
    return None


@dataclass(frozen=True)
class UpdateResult:
    before: str
    after: str
    kept: bool
    stopped: bool
    discarded: bool
    difference: str
    message: str
    target_revision: str | None = None
    recorded_revision: str | None = None

    def as_dict(self) -> dict:
        return {
            "before": self.before,
            "after": self.after,
            "target_revision": self.target_revision,
            "recorded_revision": self.recorded_revision,
            "kept": self.kept,
            "stopped": self.stopped,
            "discarded": self.discarded,
            "difference": self.difference or None,
            "message": self.message,
        }


def perform(
    project: Path,
    upstream_repo: Path,
    *,
    ref: str | None = None,
    dry_run: bool = False,
    compatibility: bool = False,
    discard: bool = False,
    recorded_ref: str | None = None,
) -> UpdateResult:
    """Compare, then replace only framework/. Application bytes are checked."""
    project = project.resolve()
    upstream_repo = upstream_repo.resolve()
    local = project / "framework"
    before = _version_of(local)
    if not local.is_dir():
        return UpdateResult(before, before, False, True, False, "", "framework tree is missing")

    if dry_run and compatibility:
        return UpdateResult(before, before, False, True, False, "", "choose --dry-run or --check, not both")
    try:
        if is_reference(project):
            return UpdateResult(before, before, False, True, False, "", "cannot update the reference implementation")
    except (OSError, ValueError) as exc:
        return UpdateResult(before, before, False, True, False, "", f"invalid project identity: {exc}")

    pin = project / IMPORTED
    state = _git(project, "status", "--porcelain", "--", IMPORTED)
    if state.returncode:
        return UpdateResult(before, before, False, True, False, "", "cannot read git status")
    if state.stdout.strip() or pin.is_symlink() or (pin.exists() and not pin.is_file()):
        return UpdateResult(before, before, False, True, False, "", "stopped: local import record")
    if pin.is_file() and not recorded_ref:
        recorded_ref = pin.read_text(encoding="utf-8").strip()
        if not recorded_ref:
            return UpdateResult(before, before, False, True, False, "", "stopped: empty import record")
    recorded = recorded_ref or f"v{before}"
    with tempfile.TemporaryDirectory() as scratch:
        baseline = Path(scratch) / "baseline"
        error = _extract(upstream_repo, recorded, baseline)
        if error is not None:
            return UpdateResult(before, before, False, True, False, "", error)
        difference = tree_diff(local, baseline / "framework")

    dirty = framework_status(project)
    if dirty is None:
        return UpdateResult(before, before, False, True, False, difference, "cannot read git status")
    if dirty.strip():
        shown = dirty.strip()
        if difference:
            shown = f"{shown}\n{difference}"
        return UpdateResult(
            before, before, False, True, False, shown, "stopped: uncommitted framework changes"
        )

    # A committed difference stops a replacement. A dry run reports it and
    # changes nothing. Compatibility checks run in an isolated project copy.
    if difference and not discard and not dry_run and not compatibility:
        return UpdateResult(
            before,
            before,
            False,
            True,
            False,
            difference,
            "stopped: committed local framework difference",
        )

    try:
        plan = _consumer(project)
        if recorded.startswith(_RUNTIME_PREFIX) and not plan.installation:
            raise ValueError("choose installation explicitly to update a runtime")
    except (OSError, ValueError) as exc:
        return UpdateResult(before, before, False, True, False, difference, f"invalid compatibility settings: {exc}")

    target = ref or "HEAD"
    resolved = _git(upstream_repo, "rev-parse", "--verify", "--end-of-options", f"{target}^{{commit}}")
    if resolved.returncode:
        return UpdateResult(before, before, False, True, False, difference, f"unknown ref: {target}")
    target_revision = resolved.stdout.strip()
    previous = recorded_revision(recorded)
    revision = target_revision
    if plan.installation == "runtime":
        revision = _RUNTIME_PREFIX + revision
    installed = "runtime" if recorded.startswith(_RUNTIME_PREFIX) else "full"
    scope = f"; installation: {installed} -> {plan.installation}" if plan.installation else ""
    if (
        not dry_run
        and not compatibility
        and not difference
        and revision == recorded
        and pin.is_file()
        and pin.read_text(encoding="utf-8").strip() == revision
    ):
        return UpdateResult(before, before, False, False, False, "", "already up to date" + scope, target_revision, previous)
    with tempfile.TemporaryDirectory() as scratch:
        source = f"recorded {previous}, " if previous else ""
        scope += f" ({source}target {target_revision})"
        preview = Path(scratch) / "project"
        error = _extract(upstream_repo, revision, preview)
        if error is not None:
            return UpdateResult(before, before, False, True, False, difference, error, target_revision, previous)
        candidate = preview / "framework"
        after = _version_of(candidate)
        if dry_run:
            message = f"dry run: {before} -> {after}; nothing replaced{scope}"
            if difference:
                message += "; local difference"
            return UpdateResult(before, after, False, False, False, difference, message, target_revision, previous)
        try:
            # Gates can create files. Only install the original extracted revision.
            with tempfile.TemporaryDirectory() as work:
                copy = Path(work) / project.name
                copy.mkdir()
                _copy_input(candidate, copy / "framework")
                error = _check_candidate(project, copy, plan)
        except (OSError, ValueError) as exc:
            error = f"compatibility check failed: {exc}"
        if error:
            return UpdateResult(before, after, False, True, False, difference, error, target_revision, previous)
        extra = len(plan.gates) - 1
        scope += f"; {extra} additional gate{'s' if extra > 1 else ''} passed" if extra > 0 else ""
        if compatibility:
            message = f"compatibility check: {before} -> {after}; project unchanged{scope}"
            if difference:
                message += "; local difference preserved"
            return UpdateResult(before, after, False, False, False, difference, message, target_revision, previous)
        if replace_framework(project, candidate, quiet=True, revision=revision):
            return UpdateResult(before, before, False, True, False, difference, "framework replace failed", target_revision, previous)

    message = f"framework replaced: {before} -> {after}{scope}"
    discarded = bool(difference and discard)
    if discarded:
        message += "; discarded a committed local difference"
    return UpdateResult(before, after, True, False, discarded, difference, message, target_revision, previous)


# Older frameworks may ignore the whole table and still pass the catalog gate.
_CHECK_OPTIONS = """
import os
import sys
from pathlib import Path
root = Path.cwd()
sys.path.insert(0, str(root))
from framework.config import load
try:
    prefix = sys.argv[1]
    if prefix:
        variable = prefix + "APP_MESSAGE"
        os.environ.pop(variable, None)
        os.environ.pop("CKELETIN_APP_MESSAGE", None)
        default = load(root).value("app.message")
        os.environ["CKELETIN_APP_MESSAGE"] = default + "-shared"
        if load(root).value("app.message") != default:
            raise SystemExit("candidate ignores env_prefix isolation")
        os.environ[variable] = default + "-scoped"
    settings = load(root)
    if prefix and settings.value("app.message") != default + "-scoped":
        raise SystemExit("candidate ignores env_prefix")
    for key in sys.argv[2:]:
        settings.value(key)
except KeyError as exc:
    raise SystemExit(exc.args[0]) from None
"""


# -I ignores PYTHONPATH and user site packages. Keep installed dependencies,
# but require the selected entry point to resolve inside the disposable copy.
_RUN_PREVIEW = """
import importlib.util, pathlib, runpy, sys
root = pathlib.Path(sys.argv[1]).resolve()
source, module = sys.argv[2:4]
sys.path.insert(0, str(root))
if source != "app":
    sys.path.insert(1, str(root / source))
spec = importlib.util.find_spec(module)
if spec and spec.submodule_search_locations is not None:
    module += ".__main__"
    spec = importlib.util.find_spec(module)
if not spec or not spec.origin or not pathlib.Path(spec.origin).resolve().is_relative_to(root / source):
    raise SystemExit("entry point outside preview source: " + module)
sys.argv = [module, *sys.argv[4:]]
runpy.run_module(module, run_name="__main__", alter_sys=True)
"""


def _check_candidate(project: Path, preview: Path, plan: _Preview | None = None) -> str | None:
    """Check all entry points before running any gate in the disposable tree."""
    try:
        plan = plan or _consumer(project)
        source = plan.source
        tree = project / source
        if not tree.is_dir() or tree.is_symlink() or any(p.is_symlink() for p in tree.rglob("*")):
            return f"compatibility check failed: missing or linked source in {source}"
        for gate in plan.gates:
            parts = gate.module.split(".")
            if parts[0] == source:
                parts = parts[1:]
            entry = tree.joinpath(*parts)
            if not ((entry / "__main__.py").is_file() or (parts and entry.with_suffix(".py").is_file())):
                return f"compatibility check failed: missing module {gate.module} in {source}"
        if any(gate.cwd == "repository" for gate in plan.gates):
            root = _git(project, "rev-parse", "--show-toplevel")
            if root.returncode or Path(root.stdout.strip()).resolve() != project.parent:
                raise ValueError("repository gate requires the project directly under the repository root")
            for name in plan.repository_inputs:
                _copy_input(project.parent / name, preview.parent / name)
        shutil.copytree(tree, preview / source, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        for name in ("ckeletin-project.toml", "VERSION"):
            if (project / name).is_file():
                _copy_input(project / name, preview / name)
        for name in plan.inputs:
            _copy_input(project / name, preview / name)
        commands = [("compile", preview, ["-m", "compileall", "-q", source, "framework"])]
        scoped = plan.prefix if plan.prefix != ENV_PREFIX else ""
        if plan.project_keys or scoped:
            commands.append(("project options", preview, ["-c", _CHECK_OPTIONS, scoped, *plan.project_keys]))
        for index, gate in enumerate(plan.gates, 1):
            cwd = preview.parent if gate.cwd == "repository" else preview
            commands.append((f"gate {index} ({gate.module}, {gate.cwd})", cwd,
                             ["-c", _RUN_PREVIEW, str(preview), source, gate.module, *gate.args]))
        # Catalog and other preview commands must not enter the user's default history.
        with tempfile.TemporaryDirectory() as state:
            key = "LOCALAPPDATA" if os.name == "nt" else "XDG_STATE_HOME"
            env = os.environ | {key: state}
            for label, cwd, command in commands:
                result = subprocess.run(
                    [sys.executable, "-I", *command], cwd=cwd, env=env, capture_output=True, text=True, check=False,
                )
                if result.returncode:
                    detail = (result.stderr or result.stdout).strip() or f"exit {result.returncode}"
                    return f"compatibility check failed: {label}: {detail}"
    except (OSError, ValueError) as error:
        return f"compatibility check failed: {error}"
    return None


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        print("usage: python -m framework.update PROJECT UPSTREAM", file=sys.stderr)
        return 2
    return replace_framework(Path(args[0]), Path(args[1]))


if __name__ == "__main__":
    raise SystemExit(main())
