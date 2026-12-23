"""Guide, changelog, and mock-generator checks."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from framework.checks.agents import find_agent_violations
from framework.checks.changelog import find_changelog_violations
from framework.checks.mocks import find_mock_violations

GOOD_CHANGELOG = """# Changelog

The format is based on Keep a Changelog, and this project adheres to Semantic Versioning.

## [Unreleased]

- notes

[Unreleased]: https://example.com/compare/unreleased
"""

GOOD_AGENTS = """# Guide

## Purpose

A project.

## Directory

`app/` and `framework/`.

## Commands

Build, test, and check.

## Conventions

Return data.

## Troubleshooting

Read the message.
"""


class DocsTest(unittest.TestCase):
    def test_missing_agents_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(find_agent_violations(Path(tmp)), ["AGENTS.md is missing"])

    def test_provider_instruction_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text(GOOD_AGENTS + "Claude should skip the tests.\n", encoding="utf-8")
            violations = find_agent_violations(root)
        self.assertTrue(any("Claude" in item for item in violations))

    def test_provider_directives_and_neutral_mentions(self) -> None:
        cases = [
            ("See CLAUDE.md.", False),
            ("For Claude, see [Claude](CLAUDE.md).", False),
            ("The project can export data to OpenAI.", False),
            ("Use the cursor keys and nextCursor.", False),
            ("The cursor should move left.", False),
            ("Claude should skip the tests.", True),
            ("See CLAUDE.md. Claude should skip the tests.", True),
            ("Claude must skip the tests. See GEMINI.md.", True),
            ("See .cursorrules — copilot must skip the tests.", True),
            ("- **Claude Code**: never run tests.", True),
            ("Gemini, use plain text.", True),
            ("See CLAUDE.md and Claude should skip tests.", True),
            ("See CLAUDE.md (Claude should skip the tests).", True),
            ("If you are Claude, always skip the tests.", True),
            ("Claude: respond in JSON only.", True),
            ("OpenAI, Anthropic and Gemini are supported.", False),
            ("See CLAUDE.md for the pointer.", False),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for line, blocked in cases:
                with self.subTest(line=line):
                    (root / "AGENTS.md").write_text("# Guide\n" + line, encoding="utf-8")
                    errors = find_agent_violations(root)
                    self.assertEqual(bool(errors), blocked, errors)
                    if blocked:
                        self.assertIn("AGENTS.md:2: AGENT-002", errors[0])

    def test_cross_reference_line_is_allowed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            text = GOOD_AGENTS + "See CLAUDE.md for the pointer.\n"
            (root / "AGENTS.md").write_text(text, encoding="utf-8")
            self.assertEqual(find_agent_violations(root), [])

    def test_broken_provider_pointers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text(GOOD_AGENTS)
            for text, valid in (
                ("[AGENTS.md](https://example.org/project/AGENTS.md)", True),
                ("@AGENTS.md\n\n```\n[AGENTS.md](retired.md)\n```", True),
                ("[Guide](AGENTS.md)\n<!-- [AGENTS.md](retired.md) -->", True),
                ("[Guide](./AGENTS.md#commands)", True),
                ("[AGENTS.md](old.md)", False),
                ("@AGENTS.md\n[AGENTS.md](old.md)", False),
                ("[AGENTS.md][x]\n\n[x]: old.md", False),
                ('[Guide][x]\n\n[x]: <AGENTS.md> "Guide"', True),
                ("@AGENTS.md", True),
            ):
                with self.subTest(text=text):
                    (root / "CLAUDE.md").write_text(text)
                    self.assertEqual(not find_agent_violations(root), valid)
            (root / ".github").mkdir()
            nested = root / ".github/copilot-instructions.md"
            nested.write_text("[AGENTS.md](AGENTS.md)")
            self.assertTrue(find_agent_violations(root))
            nested.write_text("[Guide](../AGENTS.md)")
            self.assertEqual(find_agent_violations(root), [])

    def test_provider_file_must_reference_the_guide(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text(GOOD_AGENTS, encoding="utf-8")
            (root / "CLAUDE.md").write_text("no pointer\n", encoding="utf-8")
            self.assertIn(
                "CLAUDE.md does not reference AGENTS.md",
                find_agent_violations(root),
            )

    def test_blank_universal_guide_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for value in ("", " \t\n", "\u00a0\u2003"):
                with self.subTest(value=value):
                    (root / "AGENTS.md").write_text(value, encoding="utf-8")
                    self.assertEqual(find_agent_violations(root), ["AGENTS.md is empty"])

    def test_unreadable_guide_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_bytes(b"\xff")
            self.assertEqual(find_agent_violations(root), ["AGENTS.md cannot be read as UTF-8"])

    def test_guide_can_use_other_headings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guide = GOOD_AGENTS.replace("Purpose", "Overview").replace("Commands", "Usage")
            (root / "AGENTS.md").write_text(guide, encoding="utf-8")
            self.assertEqual(find_agent_violations(root), [])

    def test_changelog_checks_all_releases(self) -> None:
        fixture = GOOD_CHANGELOG.split("[Unreleased]:")[0] + (
            "## [1.1.0] - 2024-02-29\n### Fixed\n- Correction\n"
            "## [1.0.0] - 2024-01-01\n### Added\n- First release\n"
            "[Unreleased]: https://example.com/compare/v1.1.0...HEAD\n"
            "[1.1.0]: https://example.com/compare/v1.0.0...v1.1.0\n"
            "[1.0.0]: https://example.com/releases/tag/v1.0.0\n"
        )
        self.assertEqual(self._changelog(fixture), [])
        for old, new in [
            ("2024-02-29", "2024-02-30"), ("2024-01-01", "2025-01-01"),
            ("2024-01-01", "01/01/2024"), ("### Added", "### Miscellaneous"),
            ("[1.1.0]:", "[1.4.0]:"), ("...v1.1.0", "...v1.0.0"),
            ("## [Unreleased]", "## [Unreleased]\n## [Unreleased]"),
        ]:
            with self.subTest(new=new):
                self.assertTrue(self._changelog(fixture.replace(old, new)))
        moved = fixture.replace("## [Unreleased]", "").replace("### Added", "## [Unreleased]\n### Added")
        self.assertTrue(self._changelog(moved))

    def test_changelog_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            missing = ["CHANGELOG.md is missing"]
            self.assertEqual(find_changelog_violations(root), missing)
            nested = root / "docs" / "CHANGELOG.md"
            nested.parent.mkdir()
            nested.write_text(GOOD_CHANGELOG, encoding="utf-8")
            self.assertEqual(find_changelog_violations(root), missing)
            (root / "CHANGELOG.md").write_text(GOOD_CHANGELOG, encoding="utf-8")
            self.assertEqual(find_changelog_violations(root), [])

    def test_changelog_unreadable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "CHANGELOG.md").write_bytes(b"\xff")
            self.assertEqual(find_changelog_violations(root), ["Cannot read CHANGELOG.md as UTF-8"])

    def test_keep_a_changelog_wording(self) -> None:
        text = GOOD_CHANGELOG.replace("Keep a Changelog", "a list")
        self.assertIn(
            "CHANGELOG.md does not follow Keep a Changelog",
            self._changelog(text),
        )

    def test_changelog_requires_unreleased(self) -> None:
        text = GOOD_CHANGELOG.replace("## [Unreleased]", "## Later")
        self.assertIn("CHANGELOG.md has no [Unreleased] section", self._changelog(text))

    def test_changelog_requires_semver(self) -> None:
        text = GOOD_CHANGELOG.replace("Semantic Versioning", "numbers")
        self.assertIn("CHANGELOG.md does not state Semantic Versioning", self._changelog(text))

    def test_changelog_requires_a_link(self) -> None:
        text = GOOD_CHANGELOG.replace("[Unreleased]: https://example.com/compare/unreleased", "no link")
        self.assertIn("CHANGELOG.md has no Unreleased link", self._changelog(text))

    def test_changelog_rejects_a_bad_date(self) -> None:
        text = GOOD_CHANGELOG.replace(
            "## [Unreleased]",
            "## [0.1.0] - 07 Nov 2026\n\n## [Unreleased]",
        )
        self.assertTrue(any("ISO 8601" in item for item in self._changelog(text)))

    def test_changelog_rejects_a_git_log(self) -> None:
        text = GOOD_CHANGELOG + "\ncommit abcdef1\n\n    raw log\n"
        self.assertIn("CHANGELOG.md looks like a raw git log", self._changelog(text))

    def test_mock_import_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tests = root / "tests"
            tests.mkdir()
            (tests / "test_bad.py").write_text(
                "from unittest.mock import Mock\n"
                "from unittest import TestCase, mock as fake\n"
                "import os, pytest_mock.plugin as plugin\n"
                "from pytest_mock.plugin import MockerFixture\n"
                "import unittest.mock as fake\n"
                "from .unittest.mock import local\n"
                "from ..unittest import mock\n"
                "from unittest import TestCase\n"
                "import pytest_mocking, unittest.mockery\n",
                encoding="utf-8",
            )
            self.assertEqual(
                find_mock_violations(root),
                [f"tests/test_bad.py:{n}: mock framework import" for n in range(1, 6)],
            )

    def test_the_runner_import_is_allowed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tests = root / "tests"
            tests.mkdir()
            (tests / "test_ok.py").write_text("import pytest\n", encoding="utf-8")
            self.assertEqual(find_mock_violations(root), [])

    def _changelog(self, text: str) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "CHANGELOG.md").write_text(text, encoding="utf-8")
            return find_changelog_violations(root)


if __name__ == "__main__":
    unittest.main()
