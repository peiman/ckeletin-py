"""Replace the framework tree. Application files stay byte for byte.

The names in REWRITTEN_NAMES are rewritten so the tree belongs to the derived
project. They are not a local difference. The set is empty: this framework
does not rewrite paths.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

REWRITTEN_NAMES: frozenset[str] = frozenset()
IMPORTED = ".ckeletin-imported"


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


def replace_framework(
    project: Path, upstream: Path, *, quiet: bool = False, revision: str | None = None
) -> int:
    project = project.resolve()
    upstream = upstream.resolve()
    dest = project / "framework"
    app = project / "app"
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


def _default_ref(upstream_repo: Path) -> str:
    for candidate in ("main", "master"):
        found = _git(upstream_repo, "rev-parse", "--verify", "--quiet", candidate)
        if found.returncode == 0:
            return candidate
    return "HEAD"


def _extract(repo: Path, ref: str, dest: Path) -> str | None:
    raw = subprocess.run(
        ["git", "-C", str(repo), "archive", ref, "framework"],
        capture_output=True,
        check=False,
    )
    if raw.returncode != 0:
        return raw.stderr.decode(errors="replace").strip() or f"cannot read {ref}"
    dest.mkdir(parents=True)
    untar = subprocess.run(
        ["tar", "-x", "-C", str(dest)],
        input=raw.stdout,
        capture_output=True,
        check=False,
    )
    if untar.returncode != 0 or not (dest / "framework").is_dir():
        return "upstream framework tree is missing"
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

    def as_dict(self) -> dict:
        return {
            "before": self.before,
            "after": self.after,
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

    target = ref or _default_ref(upstream_repo)
    resolved = _git(upstream_repo, "rev-parse", "--verify", "--end-of-options", f"{target}^{{commit}}")
    if resolved.returncode:
        return UpdateResult(before, before, False, True, False, difference, f"unknown ref: {target}")
    revision = resolved.stdout.strip()
    if (
        not dry_run
        and not compatibility
        and not difference
        and revision == recorded
        and pin.is_file()
        and pin.read_text(encoding="utf-8").strip() == revision
    ):
        return UpdateResult(before, before, False, False, False, "", "already up to date")
    with tempfile.TemporaryDirectory() as scratch:
        preview = Path(scratch) / "project"
        error = _extract(upstream_repo, revision, preview)
        if error is not None:
            return UpdateResult(before, before, False, True, False, difference, error)
        candidate = preview / "framework"
        after = _version_of(candidate)
        if dry_run:
            message = f"dry run: {before} -> {after}; nothing replaced"
            if difference:
                message += "; local difference"
            return UpdateResult(before, after, False, False, False, difference, message)
        error = _check_candidate(project, preview)
        if error:
            return UpdateResult(before, after, False, True, False, difference, error)
        if compatibility:
            message = f"compatibility check: {before} -> {after}; project unchanged"
            if difference:
                message += "; local difference preserved"
            return UpdateResult(before, after, False, False, False, difference, message)
        if replace_framework(project, candidate, quiet=True, revision=revision):
            return UpdateResult(before, before, False, True, False, difference, "framework replace failed")

    message = f"framework replaced: {before} -> {after}"
    discarded = bool(difference and discard)
    if discarded:
        message += "; discarded a committed local difference"
    return UpdateResult(before, after, True, False, discarded, difference, message)


def _check_candidate(project: Path, preview: Path) -> str | None:
    """Compile the consumer against the candidate and exercise its entry point."""
    shutil.copytree(project / "app", preview / "app", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for name in ("ckeletin-project.toml", "VERSION"):
        if (project / name).is_file():
            shutil.copyfile(project / name, preview / name)
    commands = [["compileall", "-q", "app", "framework"]]
    if (preview / "app" / "__main__.py").is_file():
        commands.append(["app", "--output", "json", "catalog"])
    for args in commands:
        result = subprocess.run(
            [sys.executable, "-m", *args], cwd=preview, capture_output=True, text=True, check=False,
        )
        if result.returncode:
            return "compatibility check failed: " + (result.stderr or result.stdout).strip()
    return None


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        print("usage: python -m framework.update PROJECT UPSTREAM", file=sys.stderr)
        return 2
    return replace_framework(Path(args[0]), Path(args[1]))


if __name__ == "__main__":
    raise SystemExit(main())
