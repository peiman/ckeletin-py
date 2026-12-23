"""CHANGELOG.md shape. Dates are ISO. The file is not a git log dump."""

from __future__ import annotations

from datetime import date
import re
from pathlib import Path

VERSION_HEADING = re.compile(r"^## \[(\d+\.\d+\.\d+)\] - (\d{4}-\d{2}-\d{2})\s*$")


def find_changelog_violations(root: Path) -> list[str]:
    path = root / "CHANGELOG.md"
    if not path.is_file():
        return ["CHANGELOG.md is missing"]
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ["Cannot read CHANGELOG.md as UTF-8"]
    violations: list[str] = []
    if "## [Unreleased]" not in text:
        violations.append("CHANGELOG.md has no [Unreleased] section")
    if "Keep a Changelog" not in text:
        violations.append("CHANGELOG.md does not follow Keep a Changelog")
    if "Semantic Versioning" not in text and "SemVer" not in text:
        violations.append("CHANGELOG.md does not state Semantic Versioning")
    linked = any(line.startswith("[Unreleased]:") and "://" in line for line in text.splitlines())
    if not linked:
        violations.append("CHANGELOG.md has no Unreleased link")
    if re.search(r"(?m)^commit [0-9a-f]{7,40}\b", text):
        violations.append("CHANGELOG.md looks like a raw git log")
    headings = [line for line in text.splitlines() if line.startswith("## [")]
    if headings[:1] != ["## [Unreleased]"] or headings.count("## [Unreleased]") != 1:
        violations.append("CHANGELOG.md requires one leading Unreleased heading")
    versions = []
    previous_date = None
    links = {}
    for number, line in enumerate(text.splitlines(), start=1):
        link = re.fullmatch(r"\[([^]]+)\]: (https?://\S+)", line)
        if link:
            if link[1] in links:
                violations.append(f"CHANGELOG.md:{number}: duplicate reference")
            links[link[1]] = link[2]
        if line.startswith("### ") and line[4:] not in {
            "Added", "Changed", "Deprecated", "Removed", "Fixed", "Security",
        }:
            violations.append(f"CHANGELOG.md:{number}: unknown category")
        if line.startswith("## [") and not line.startswith("## [Unreleased]"):
            match = VERSION_HEADING.fullmatch(line)
            if not match:
                violations.append(f"CHANGELOG.md:{number}: version heading is not ISO 8601")
                continue
            versions.append(match[1])
            try:
                released = date.fromisoformat(match[2])
            except ValueError:
                violations.append(f"CHANGELOG.md:{number}: invalid calendar date")
                continue
            if previous_date and released > previous_date:
                violations.append(f"CHANGELOG.md:{number}: releases must be newest first")
            previous_date = released
    if len(versions) != len(set(versions)):
        violations.append("CHANGELOG.md contains a repeated version")
    for newer, older in zip(["Unreleased"] + versions, versions):
        target = "HEAD" if newer == "Unreleased" else f"v{newer}"
        if not links.get(newer, "").endswith(f"/compare/v{older}...{target}"):
            violations.append(f"CHANGELOG.md needs a comparison from {older} to {newer}")
    if versions and versions[-1] not in links:
        violations.append("CHANGELOG.md needs an initial release link")
    return violations
