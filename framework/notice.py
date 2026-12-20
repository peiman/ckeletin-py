"""Tell a derived project that a newer framework exists. Never fails the gate."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from framework import require_python

require_python()

import tomllib

from framework.project import read_identity
from framework.semver import is_newer
from framework.update import IMPORTED, recorded_revision

UPDATE_COMMAND = "python -m app update --upstream PATH"


@dataclass(frozen=True)
class Notice:
    shown: bool
    reason: str
    current: str | None = None
    latest: str | None = None
    update_available: bool = False
    upstream_revision: str | None = None
    recorded_revision: str | None = None

    def as_dict(self) -> dict:
        return {
            "shown": self.shown,
            "reason": self.reason,
            "current": self.current,
            "latest": self.latest,
            "upstream_revision": self.upstream_revision,
            "recorded_revision": self.recorded_revision,
            "update_available": self.update_available,
            "command": UPDATE_COMMAND if self.shown else None,
        }

    def prose(self) -> str:
        if not self.shown:
            return ""
        return (
            f"framework {self.latest} is available (you have {self.current}). "
            f"Run: {UPDATE_COMMAND}"
        )


def _ci() -> bool:
    return any(os.environ.get(key, "").strip().lower() in {"1", "true"} for key in ("CI", "GITHUB_ACTIONS"))


def _git(root: Path, *args: str, timeout: int = 2) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def _version_at(root: Path, ref: str) -> str | None:
    result = _git(root, "show", f"{ref}:framework/VERSION")
    if result is None or result.returncode != 0:
        return None
    return result.stdout.strip() or None


def _upstream(root: Path) -> tuple[str | None, str | None]:
    """Read origin's framework version. A missing remote or a failed read is unavailable."""
    result = _git(root, "remote", "get-url", "origin")
    if result is None or result.returncode != 0:
        return None, None
    remote = result.stdout.strip()
    local = root / remote
    if local.is_dir() and not (local / ".git").exists():
        # A plain local distribution may have a VERSION but no Git history.
        version = local / "framework" / "VERSION"
        if version.is_file():
            return version.read_text(encoding="utf-8").strip() or None, None
    # Ask the remote for its current default even if origin/main is cached.
    # Do not overwrite another operation's FETCH_HEAD or fetch unrelated tags.
    ref = "refs/ckeletin/notice"
    fetched = _git(root, "fetch", "--no-tags", "--no-write-fetch-head", "origin", f"+HEAD:{ref}", timeout=5)
    if fetched is None or fetched.returncode != 0:
        return None, None
    # Read VERSION from the exact object named in the result. A second
    # fetch could move the notice ref between these two reads.
    resolved = _git(root, "rev-parse", "--verify", f"{ref}^{{commit}}")
    if resolved is None or resolved.returncode != 0:
        return None, None
    revision = resolved.stdout.strip()
    return _version_at(root, revision), revision


def upstream_version(root: Path) -> str | None:
    return _upstream(root)[0]


def look_for_update(root: Path, upstream: Path | None = None) -> Notice:
    if os.environ.get("CKELETIN_NO_UPDATE_NOTICE") == "1":
        return Notice(False, "disabled")
    if _ci():
        return Notice(False, "ci")
    try:
        identity = read_identity(root)
    except tomllib.TOMLDecodeError:
        return Notice(False, "unavailable")
    if identity.role == "implementation":
        return Notice(False, "upstream")
    version_file = root / "framework" / "VERSION"
    if not version_file.is_file():
        return Notice(False, "unavailable")
    current = version_file.read_text(encoding="utf-8").strip()
    revision = None
    if upstream is not None and (upstream / "framework" / "VERSION").is_file():
        latest = (upstream / "framework" / "VERSION").read_text(encoding="utf-8").strip()
    elif upstream is None:
        latest, revision = _upstream(root)
    else:
        latest = None
    if not latest:
        return Notice(False, "unavailable", current=current)
    try:
        available = is_newer(latest, current)
    except ValueError:
        return Notice(False, "unavailable", current=current)
    pin = root / IMPORTED
    previous = None
    try:
        if not pin.is_symlink() and pin.is_file():
            previous = recorded_revision(pin.read_text(encoding="utf-8").strip())
    except (OSError, UnicodeError):
        pass  # An unreadable import record must not fail the ordinary check.
    return Notice(
        available, "available" if available else "current", current=current, latest=latest,
        update_available=available, upstream_revision=revision, recorded_revision=previous,
    )
