"""The quality gate. It reports an available update and does not fail for one."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import sys
from pathlib import Path

from framework.checks.agents import find_agent_violations
from framework.checks.changelog import find_changelog_violations
from framework.checks.config_keys import find_raw_config_gets
from framework.checks.layers import find_layer_violations
from framework.checks.mocks import find_mock_violations
from framework.checks.thin_commands import find_fat_commands
from framework.config import REGISTRY, env_name, project_environment
from framework.conform import run_conform
from framework.project import is_reference
from framework.walk import ignore_nested, needs_copy


def static_failures(root: Path) -> list[str]:
    failures: list[str] = []
    failures += find_layer_violations(root)
    failures += find_raw_config_gets(root)
    failures += find_fat_commands(root)
    failures += find_agent_violations(root)
    failures += find_changelog_violations(root)
    failures += find_mock_violations(root)
    if is_reference(root):
        code, message = run_conform(root)
        if code != 0:
            failures.append(message)
    return failures


def coverage_failures(root: Path) -> list[str]:
    """Run the suite under coverage. The floor lives in .coveragerc. No exclusions."""
    if needs_copy(root):
        with tempfile.TemporaryDirectory(prefix="ckeletin-coverage-") as tmp:
            project = Path(tmp) / "project"
            shutil.copytree(root, project, ignore=ignore_nested)
            # Existing consumer probes run .venv/bin/lint-imports directly.
            # Only expose the active POSIX environment, never a foreign one.
            venv = root / ".venv"
            if os.name == "posix" and venv.is_dir() and venv.samefile(sys.prefix):
                (project / ".venv").symlink_to(sys.prefix, target_is_directory=True)
            return _run_coverage(project)
    return _run_coverage(root)


def _run_coverage(root: Path) -> list[str]:
    rc = root / ".coveragerc"
    if not rc.is_file():
        return [".coveragerc is missing"]
    env = os.environ.copy()
    # Test commands own their audit destinations. Only the outer check
    # should record its result in the caller's log.
    for variable in project_environment(root) | {env_name(key) for key in REGISTRY}:
        env.pop(variable, None)
    env["CKELETIN_COVERAGE_CHILD"] = "1"
    env["COVERAGE_FILE"] = str(root / ".coverage")
    command = [
        sys.executable,
        "-m",
        "coverage",
        "run",
        f"--rcfile={rc}",
        "-m",
        "pytest",
    ]
    with tempfile.TemporaryDirectory() as state:
        env["LOCALAPPDATA" if os.name == "nt" else "XDG_STATE_HOME"] = state
        run = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True, check=False)
    if run.returncode != 0:
        return [(run.stderr or run.stdout).strip() or "tests failed under coverage"]
    report = subprocess.run(
        [sys.executable, "-m", "coverage", "report", f"--rcfile={rc}"],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if report.returncode != 0:
        return [(report.stdout or report.stderr).strip() or "coverage is below the floor"]
    # coverage.py rounds its displayed percentage. Compare the raw counts too.
    counts = subprocess.run(
        [sys.executable, "-m", "coverage", "json", f"--rcfile={rc}", "--fail-under=0", "-o", "-"],
        cwd=root, env=env, capture_output=True, text=True, check=False,
    )
    if counts.returncode:
        return [counts.stderr.strip() or "missing statement counts"]
    try:
        totals = json.loads(counts.stdout)["totals"]
        covered, total = totals["covered_lines"], totals["num_statements"]
        if type(covered) is not int or type(total) is not int or not 0 <= covered <= total or total == 0:
            raise ValueError
    except (ValueError, KeyError, TypeError):
        return ["invalid statement counts"]
    if 100 * covered < 85 * total:
        return [f"{covered}/{total} statements covered, below 85%"]
    return []


def gate_result(root: Path) -> tuple[int, list[str]]:
    failures = static_failures(root)
    if os.environ.get("CKELETIN_COVERAGE_CHILD") != "1":
        failures.extend(coverage_failures(root))
    return (1 if failures else 0, failures)
