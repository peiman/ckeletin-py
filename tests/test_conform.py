"""The conformance generator fails closed and the report matches the mapping."""

from __future__ import annotations

import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from framework import conform
from framework.checks.config_keys import find_raw_config_gets
from framework.checks.gate import coverage_failures, static_failures
from framework.checks.thin_commands import LIMIT, find_fat_commands
from framework.conform import feedback_for, generate, run_conform, write_outputs
from framework.mapping import CLAIMS
from framework.release import release_gate
from tests.support import ROOT, copy_project, temporary_env


class ConformTest(unittest.TestCase):
    def test_require_reference_applies_to_both_gates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for identity in ("", "invalid toml", 'role = "implementation"\nname = "typo"',
                             'role = "derived"\nname = ""', 'role = "derived"\nname = 1',
                             'role = "unknown"\nname = "demo"'):
                (root / "ckeletin-project.toml").write_text(identity)
                for gate in (run_conform, release_gate):
                    with self.subTest(identity=identity, gate=gate.__name__):
                        code, message = gate(root)
                        self.assertNotEqual(code, 0)
                        self.assertIn("verified nothing", message)
            (root / "ckeletin-project.toml").write_text('role = "derived"\nname = "demo"')
            for gate in (run_conform, release_gate):
                with temporary_env(CKELETIN_REQUIRE_REFERENCE="1"):
                    code, message = gate(root)
                    self.assertNotEqual(code, 0)
                    self.assertIn("verified nothing", message)
                self.assertEqual(gate(root)[0], 0)

    def test_coverage_children_do_not_inherit_the_caller_audit_log(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".coveragerc").write_text("[run]\nsource = sample\n")
            (root / "ckeletin-project.toml").write_text('env_prefix = "CEDAR_"\n')
            (root / "sample.py").write_text(
                "import os\nlog = os.environ.get('CEDAR_APP_LOG_FILE') or os.environ.get('CKELETIN_APP_LOG_FILE')\n"
            )
            (root / "test_sample.py").write_text(
                "import sample\ndef test_log():\n    assert sample.log is None\n"
            )
            with temporary_env(CKELETIN_APP_LOG_FILE="shared.log", CEDAR_APP_LOG_FILE="caller.log"):
                self.assertEqual(coverage_failures(root), [])

    def test_exact_coverage_floor(self) -> None:
        for covered, accepted in [(849, False), (850, True)]:
            with self.subTest(covered=covered), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / ".coveragerc").write_text((ROOT / ".coveragerc").read_text())
                for name in ("app", "framework"):
                    (root / name).mkdir()
                    (root / name / "__init__.py").write_text("")
                (root / "app/example.py").write_text(
                    "def hit():\n" + "    n = 1\n" * (covered - 2)
                    + "def miss():\n" + "    n = 1\n" * (1000 - covered)
                )
                (root / "test_app.py").write_text(
                    "from app import example\ndef test_hit():\n    example.hit()\n"
                )
                failures = coverage_failures(root)
                self.assertEqual(not failures, accepted, failures)
                if failures:
                    self.assertIn("849/1000", failures[0])

    def test_missing_requirement_fails_closed(self) -> None:
        claims = {key: value for key, value in CLAIMS.items() if key != "CKSPEC-ARCH-001"}
        report, _audit, errors = generate(ROOT, claims)
        self.assertEqual(report, "")
        self.assertTrue(any("CKSPEC-ARCH-001" in item for item in errors))

    def test_dangling_anchor_fails(self) -> None:
        claims = deepcopy(CLAIMS)
        claims["CKSPEC-ARCH-001"]["violation_tests"] = ["tests/test_layers.py::LayersTest.missing"]
        report, _audit, errors = generate(ROOT, claims)
        self.assertEqual(report, "")
        self.assertTrue(any("missing" in item for item in errors))

    def test_enforcement_without_proof_fails(self) -> None:
        claims = deepcopy(CLAIMS)
        claims["CKSPEC-ARCH-001"]["violation_tests"] = []
        claims["CKSPEC-ARCH-001"]["violation_evidence"] = ""
        _report, _audit, errors = generate(ROOT, claims)
        self.assertTrue(any("no violation proof" in item for item in errors))

    def test_unknown_rung_fails(self) -> None:
        claims = deepcopy(CLAIMS)
        claims["CKSPEC-ENF-002"]["enforcement_level"] = "design"
        _report, _audit, errors = generate(ROOT, claims)
        self.assertTrue(any("unknown enforcement level" in item for item in errors))

    def test_gap_is_required(self) -> None:
        claims = deepcopy(CLAIMS)
        claims["CKSPEC-ENF-003"]["gap"] = ""
        missing = "CKSPEC-ARCH-005"
        del claims[missing]["gap"]
        expected = [missing, "CKSPEC-ENF-003"]
        for key, gap in zip(sorted(claims), (None, True, 3, {"reason": "pending"}, "  ", " tOdO ", "TbD", "n/a", "-")):
            claims[key]["gap"] = gap
            expected.append(key)
        claims["CKSPEC-ARCH-006"].update(enforcement_level="compile-time", gap="")
        expected.append("CKSPEC-ARCH-006")
        report, audit, errors = generate(ROOT, claims)
        self.assertCountEqual(errors, [f"{key}: enforcement gap is not documented" for key in expected])
        self.assertEqual((report, audit), ("", ""))

    def test_placeholder_mechanisms(self):
        claims = deepcopy(CLAIMS)
        cases = ([" Tbd "], ["TODO"], ["n/A"], ["-"], [None], "check", [" ", "another check"])
        targets = [f"CKSPEC-AGENT-{number:03d}" for number in range(1, len(cases) + 1)]
        for key, checks in zip(targets, cases, strict=True):
            claims[key]["checks"] = checks
        claims["CKSPEC-ARCH-005"]["evidence"] = " TBD "
        report, audit, errors = generate(ROOT, claims)
        for key in targets:
            self.assertIn(f"{key}: enforcement mechanism is not documented", errors)
        self.assertIn("CKSPEC-ARCH-005: evidence names no file", errors)
        self.assertEqual((report, audit), ("", ""))

    def test_gap_text_still_needs_review(self):
        claims = deepcopy(CLAIMS)
        # A structural check cannot distinguish these two explanations.
        claims["CKSPEC-ARCH-005"]["gap"] = "Review needed."
        claims["CKSPEC-ARCH-002"]["gap"] = "Review dynamic imports. The TODO refers to literal names."
        claims["CKSPEC-ARCH-001"].update(enforcement_level="structural", checks=[])
        claims["CKSPEC-ARCH-003"]["checks"] = []
        claims["CKSPEC-AGENT-004"]["checks"] = []
        report, _, errors = generate(ROOT, claims)
        self.assertEqual(errors, [])
        feedback = {row["id"]: row["signals"] for row in json.loads(report)["feedback"]}
        for key in ("CKSPEC-ARCH-001", "CKSPEC-ARCH-003", "CKSPEC-AGENT-004"):
            self.assertIn("missing-check", feedback[key])

    def test_local_decision_requires_coverage_and_gap(self) -> None:
        self.addCleanup(setattr, conform, "LOCAL_DECISIONS", conform.LOCAL_DECISIONS)
        for coverage, gap, error in (
            ("declared", "Review aliases.", "coverage"), ("partial", " ", "gap"),
            ("partial", " tBd ", "gap"), ("partial", None, "gap"),
        ):
            with self.subTest(coverage=coverage):
                conform.LOCAL_DECISIONS = (("Use named keys", "framework/checks/config_keys.py::find_raw_config_gets", coverage, gap),)
                report, audit, errors = generate(ROOT)
                self.assertTrue(any(error in item for item in errors), errors)
                self.assertEqual((report, audit), ("", ""))

    def test_audit_covers_python_decisions_and_spec_enforcement(self):
        # Independent examples from AGENTS.md, README.md and the quality gate.
        # Deriving this list from the mapping would hide simultaneous omissions.
        expected = {
            "get()": "find_raw_config_gets",
            "run*": "find_fat_commands",
            "Python 3.11": "require_python",
            "project_options": "project_options",
            "env_prefix": "test_project_prefix_is_exclusive",
            "caller": "test_two_apps_outside_their_projects",
            "audit file": "test_refuse_exposed_or_linked_default_without_modifying_it",
            "late audit": "test_late_audit_failure_never_repeats_output",
            "audit history": "test_preview_keeps_catalog_out_of_user_history",
            "package": "test_declared_layout_and_import_path_are_independent",
            "self-update": "test_reference_cannot_import_even_a_valid_update",
            "runtime-v1": "test_runtime_update_keeps_checks_external_and_protects_the_installed_tree",
            "repository inputs": "test_repository_gate_blocks_preview_and_replacement",
        }
        _, audit, errors = generate(ROOT)
        self.assertEqual(errors, [])
        rows = [line.split("|")[1:-1] for line in audit.splitlines() if line.startswith("| ")]
        for decision, mechanism in expected.items():
            hits = [row for row in rows if decision in row[0] and mechanism in row[1]]
            self.assertEqual(len(hits), 1, decision)
            self.assertEqual(hits[0][2].strip(), "partial")
            self.assertTrue(hits[0][3].strip())
        requirements = json.loads(conform.SPEC_FILE.read_text())["requirements"]
        for item in requirements:
            hits = [row for row in rows if item["id"] in row[0] and item["title"] in row[0]]
            self.assertEqual(len(hits), 1, item["id"])
            _, mechanism, coverage, gap = hits[0]
            self.assertIn(coverage.strip(), ("partial", "full", "honor-system"))
            self.assertTrue(mechanism.strip() and gap.strip())

    def test_audit_rejects_broken_mechanism_and_declaration_as_coverage(self):
        self.addCleanup(setattr, conform, "LOCAL_DECISIONS", conform.LOCAL_DECISIONS)
        original = conform.LOCAL_DECISIONS
        conform.LOCAL_DECISIONS = (("Use keys", "framework/config.py::missing", "partial", "Aliases"),)
        self.assertIn("missing symbol", " ".join(generate(ROOT)[2]))
        conform.LOCAL_DECISIONS = original
        claims = deepcopy(CLAIMS)
        claims["CKSPEC-ARCH-003"]["coverage"] = "declared"
        self.assertIn("coverage", " ".join(generate(ROOT, claims)[2]))

    def test_feedback_is_generated(self) -> None:
        rows = feedback_for(
            {
                "CKSPEC-ARCH-001": {
                    "enforcement_level": "script",
                    "gap": "python has no crate boundary",
                    "checks": ["framework/checks/layers.py::layers_present"],
                }
            }
        )
        self.assertIn("python has no crate boundary", rows[0]["reason"])
        quiet = feedback_for(
            {
                "CKSPEC-TEST-001": {
                    "enforcement_level": "honor-system",
                    "gap": "order is not recoverable",
                    "checks": [],
                }
            }
        )
        self.assertIn("no automated check is named", quiet[0]["reason"])

        self.assertEqual(quiet[0]["signals"], ["missing-check", "review-enforcement"])
        self.assertEqual(rows[0]["signals"], ["review-enforcement", "missing-violation-test"])
        claim = {"checks": ["check"], "violation_evidence": "design.md", "gap": "context"}
        for level in ("compile-time", "structural"):
            claim.update(enforcement_level=level, violation_tests=[])
            self.assertEqual(feedback_for({"id": claim})[0]["signals"], ["missing-violation-test"])
            claim["violation_tests"] = ["test"]
            self.assertEqual(feedback_for({"id": claim}), [])

    def test_report_is_deterministic(self) -> None:
        first, audit_first, errors = generate(ROOT)
        second, audit_second, _errors = generate(ROOT)
        self.assertEqual(errors, [])
        self.assertEqual(first, second)
        self.assertEqual(audit_first, audit_second)
        payload = json.loads(first)
        self.assertEqual(payload["spec_version"], json.loads((ROOT / "framework/spec-requirements.json").read_text())["spec_version"])
        self.assertEqual(payload["scope"], "declarations")
        self.assertEqual(payload["spec_sha256"], json.loads((ROOT / "framework/spec-requirements.json").read_text())["content_sha256"])
        self.assertEqual(payload["summary"]["total"], len(CLAIMS))
        self.assertEqual(payload["summary"]["declared"], len(CLAIMS))
        self.assertNotIn("passed", payload["summary"])
        self.assertEqual({row["status"] for row in payload["requirements"].values()}, {"declared"})
        self.assertEqual(len(payload["feedback"]), 48)

    def test_report_matches_the_mapping(self) -> None:
        code, message = run_conform(ROOT)
        self.assertEqual(code, 0, message)

    def test_reference_release_rejects_a_noop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for identity in ("", "invalid toml", 'role = "project"\nname = "demo"'):
                (root / "ckeletin-project.toml").write_text(identity)
                with temporary_env(CKELETIN_REQUIRE_REFERENCE="1"):
                    code, message = release_gate(root)
                self.assertNotEqual(code, 0)
                self.assertIn("verified nothing", message)

    def test_release_refuses_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            reference = Path(tmp) / "reference"
            copy_project(reference)
            (reference / "ckeletin-project.toml").write_text('role = "implementation"\nname = "ckeletin-py"\n')
            audit = reference / "ENFORCEMENT.md"
            audit.unlink(missing_ok=True)
            self.assertEqual(write_outputs(reference), [])
            self.assertEqual(release_gate(reference)[0], 0)
            original = audit.read_text(encoding="utf-8")
            for check, rule in ((find_raw_config_gets, "get()"), (find_fat_commands, f"{LIMIT} lines")):
                with self.subTest(check=check.__name__):
                    rows = [line for line in original.splitlines(keepends=True)
                            if line.startswith("|") and f"::{check.__name__}" in line and rule in line]
                    self.assertEqual(len(rows), 1)
                    self.assertIn("| partial |", rows[0])
                    audit.write_text(original.replace(rows[0], ""), encoding="utf-8")
                    code, message = release_gate(reference)
                    self.assertNotEqual(code, 0)
                    self.assertIn("drift", message)
                    audit.write_text(original, encoding="utf-8")
                    self.assertEqual(release_gate(reference)[0], 0)
            (reference / "conformance-report.json").write_text("stale")
            code, message = release_gate(reference)
            self.assertNotEqual(code, 0)
            self.assertIn("refused", message)
            self.assertIn("drift", message)

    def test_static_gate_passes_here(self) -> None:
        self.assertEqual(static_failures(ROOT), [])

    def test_coverage_floor_fails_a_partial_suite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sample.py").write_text(
                "def used():\n    return 1\n\ndef unused():\n    return 2\n",
                encoding="utf-8",
            )
            tests = root / "tests"
            tests.mkdir()
            (tests / "test_sample.py").write_text(
                "import sample\n\n"
                "def test_used():\n"
                "    assert sample.used() == 1\n",
                encoding="utf-8",
            )
            (root / ".coveragerc").write_text(
                "[run]\nsource = sample\n\n[report]\nfail_under = 85\n",
                encoding="utf-8",
            )
            failures = coverage_failures(root)
        self.assertTrue(failures)
        self.assertIn("85", failures[0])

    def test_coveragerc_has_no_exclusions(self) -> None:
        text = (ROOT / ".coveragerc").read_text(encoding="utf-8")
        self.assertNotIn("exclude", text)
        self.assertNotIn("omit", text)


if __name__ == "__main__":
    unittest.main()
