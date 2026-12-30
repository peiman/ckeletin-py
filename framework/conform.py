"""Build the conformance report from the mapping. A gap fails the generator."""

from __future__ import annotations

import ast
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from framework import require_python

require_python(cli=__name__ == "__main__")

from framework.mapping import CLAIMS, LOCAL_DECISIONS
from framework.project import REFERENCE_NAME, is_reference, read_identity

SPEC_FILE = Path(__file__).with_name("spec-requirements.json")
COVERAGE = {"full", "partial", "honor-system"}
LEVELS = {"compile-time", "structural", "linter", "sast", "script", "test", "ci", "honor-system"}
ANCHOR = re.compile(
    r"((?:[\w.-]+/)*[\w.-]+\.(?:py|md|toml|json))"
    r"(?:::([A-Za-z_][\w]*(?:\.[A-Za-z_][\w]*)*))?"
)


def spec_document() -> tuple[str, list[str]]:
    payload = json.loads(SPEC_FILE.read_text(encoding="utf-8"))
    return str(payload["spec_version"]), [str(item["id"]) for item in payload["requirements"]]


def _symbols(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        if isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    names.add(f"{node.name}.{item.name}")
    return names


def _resolve(root: Path, file: str, symbol: str | None) -> str | None:
    path = root / file
    if not path.is_file():
        return f"missing file {file}"
    if symbol is None:
        return None
    if symbol not in _symbols(path):
        return f"missing symbol {file}::{symbol}"
    return None


def _anchors(text: str) -> list[tuple[str, str | None]]:
    return [(match.group(1), match.group(2)) for match in ANCHOR.finditer(text or "")]


def feedback_for(claims: dict[str, dict]) -> list[dict[str, str | list[str]]]:
    """Signals the generator adds. They are not typed into the report by hand."""
    rows = []
    for req_id in sorted(claims):
        claim = claims[req_id]
        level = claim["enforcement_level"]
        reasons = {}
        if not any(item.strip() for item in claim.get("checks") or []):
            reasons["missing-check"] = "no automated check is named"
        # ENF-002 leaves feasibility to review. Structural is equally strong.
        if level not in ("compile-time", "structural"):
            review = f"review whether stronger enforcement than {level} is feasible"
            if claim.get("gap"):
                review += f". {claim['gap']}"
            reasons["review-enforcement"] = review
        if level != "honor-system" and not any(item.strip() for item in claim.get("violation_tests") or []):
            reasons["missing-violation-test"] = "no violation test is named"
        if reasons:
            rows.append({"id": req_id, "signals": list(reasons), "reason": "; ".join(reasons.values())})
    return rows


def _documented(value: object) -> bool:
    """Reject standalone placeholders. Reviewers assess the explanation itself."""
    return isinstance(value, str) and value.strip().casefold() not in {"", "todo", "tbd", "n/a", "-"}


def validate(root: Path, claims: dict[str, dict] | None = None) -> list[str]:
    version, ids = spec_document()
    claims = CLAIMS if claims is None else claims
    errors: list[str] = []
    missing = [item for item in ids if item not in claims]
    extra = sorted(set(claims) - set(ids))
    if missing:
        errors.append("unmapped requirements: " + ", ".join(missing))
    if extra:
        errors.append("unknown requirements: " + ", ".join(extra))
    if version != "0.20.0":
        errors.append(f"spec version {version} is not 0.20.0")
    seen = set()
    for decision, check, coverage, gap in LOCAL_DECISIONS:
        if not decision.strip() or decision in seen:
            errors.append(f"{decision}: empty or repeated decision")
        seen.add(decision)
        anchor = ANCHOR.fullmatch(check) if isinstance(check, str) else None
        if not anchor or not anchor[2]:
            errors.append(f"{decision}: expected a file::symbol mechanism")
        elif problem := _resolve(root, *anchor.groups()):
            errors.append(f"{decision}: {problem}")
        if coverage not in COVERAGE:
            errors.append(f"{decision}: unknown enforcement coverage {coverage}")
        if not _documented(gap):
            errors.append(f"{decision}: enforcement gap is not documented")
    for req_id in sorted(claims):
        if req_id not in ids:
            continue
        claim = claims[req_id]
        level = str(claim.get("enforcement_level", ""))
        coverage = claim.get("coverage")
        if coverage not in COVERAGE or (coverage == "honor-system") != (level == "honor-system"):
            errors.append(f"{req_id}: invalid enforcement coverage {coverage}")
        if level not in LEVELS:
            errors.append(f"{req_id}: unknown enforcement level {level}")
            continue
        if (level != "compile-time" or coverage == "partial") and not _documented(claim.get("gap")):
            errors.append(f"{req_id}: enforcement gap is not documented")
        tests = [str(item) for item in claim.get("violation_tests") or []]
        proof = str(claim.get("violation_evidence") or "")
        if level != "honor-system" and not tests and not proof.strip():
            errors.append(f"{req_id}: enforcement claim has no violation proof")
        evidence = claim.get("evidence")
        if not _documented(evidence) or not _anchors(evidence):
            errors.append(f"{req_id}: evidence names no file")
            evidence = ""
        for file, symbol in _anchors(evidence) + _anchors(proof):
            problem = _resolve(root, file, symbol)
            if problem:
                errors.append(f"{req_id}: {problem}")
        for test in tests:
            found = _anchors(test)
            if len(found) != 1 or found[0][1] is None:
                errors.append(f"{req_id}: violation test is not file::symbol ({test})")
                continue
            problem = _resolve(root, found[0][0], found[0][1])
            if problem:
                errors.append(f"{req_id}: {problem}")
        # No checks is a feedback signal. A supplied check must name a mechanism.
        checks = claim.get("checks") or []
        if not isinstance(checks, (list, tuple)) or not all(_documented(check) for check in checks):
            errors.append(f"{req_id}: enforcement mechanism is not documented")
            continue
        for check in checks:
            for file, symbol in _anchors(check):
                problem = _resolve(root, file, symbol)
                if problem:
                    errors.append(f"{req_id}: {problem}")
    return errors


def _report(claims: dict[str, dict]) -> dict:
    version, ids = spec_document()
    counts = {"declared": 0, "partial": 0, "deferred": 0, "not-met": 0}
    requirements = {}
    for req_id in sorted(ids):
        claim = claims[req_id]
        status = str(claim["status"])
        counts[status] = counts.get(status, 0) + 1
        requirements[req_id] = {
            "checks": [str(item) for item in claim.get("checks") or []],
            "enforcement_level": claim["enforcement_level"],
            "evidence": claim["evidence"],
            "status": status,
            "violation_evidence": claim.get("violation_evidence") or None,
            "violation_tests": [str(item) for item in claim.get("violation_tests") or []],
        }
    return {
        "scope": "declarations",
        "spec_sha256": json.loads(SPEC_FILE.read_text(encoding="utf-8"))["content_sha256"],
        "implementation": REFERENCE_NAME,
        "spec_version": version,
        "requirements": requirements,
        "summary": {
            "deferred": counts["deferred"],
            "declared": counts["declared"],
            "not-met": counts["not-met"],
            "partial": counts["partial"],
            "total": len(ids),
        },
        "feedback": feedback_for(claims),
    }


def enforcement_text(claims: dict[str, dict] | None = None) -> str:
    claims = CLAIMS if claims is None else claims
    lines = [
        "# Enforcement audit",
        "",
        "These are declarations. Verification requires a run or review for the relevant source.",
        "",
        "Generated from `framework/mapping.py` and `framework/spec-requirements.json`.",
        "",
        "## Python decisions",
        "",
        "These local rules add no spec requirements. Each row names a guard or a test of the decision.",
        "",
        "| Decision | Mechanism | Coverage | Gap |",
        "| --- | --- | --- | --- |",
    ]
    for decision, check, coverage, gap in LOCAL_DECISIONS:
        lines.append(f"| {decision} | `{check}` | {coverage} | {gap} |")
    lines.extend([
        "",
        "## Spec decisions",
        "",
        "Coverage describes enforcement of the stated rule. The declaration status lives in conformance-report.json.",
        "",
        "| Decision | Mechanism | Coverage | Gap |",
        "| --- | --- | --- | --- |",
    ])
    requirements = json.loads(SPEC_FILE.read_text(encoding="utf-8"))["requirements"]
    for item in requirements:
        req_id = item["id"]
        claim = claims[req_id]
        mechanism = f"{claim['enforcement_level']} — {claim['evidence']}".replace("|", "/")
        gap = str(claim.get("gap") or "").replace("|", "/")
        lines.append(
            f"| {req_id} {item['title']} | {mechanism} | {claim['coverage']} | {gap} |"
        )
    lines.append("")
    return "\n".join(lines)


def generate(root: Path, claims: dict[str, dict] | None = None) -> tuple[str, str, list[str]]:
    claims = CLAIMS if claims is None else claims
    errors = validate(root, claims)
    if errors:
        return "", "", errors
    report = json.dumps(_report(claims), indent=2) + "\n"
    return report, enforcement_text(claims), []


@dataclass(frozen=True)
class GateResult:
    subject: str | None
    outcome: Literal["checked", "skipped", "failed"]
    code: int
    message: str

    def details(self) -> dict:
        return {"subject": self.subject, "outcome": self.outcome}


def evaluate(root: Path, command: Literal["conform", "release"]) -> GateResult:
    """Resolve the subject once. Only an explicit consumer can skip the gate."""
    try:
        identity = read_identity(root)
    except (OSError, ValueError) as exc:
        return GateResult(None, "failed", 1, f"{command} subject: unknown; verified nothing; {exc}")
    name = identity.name
    if identity.role == "derived" and name.strip():
        required = os.environ.get("CKELETIN_REQUIRE_REFERENCE") == "1"
        return GateResult(name, "skipped", int(required), (
            f"{command} subject: {name}; verified nothing; "
            f"this repository is not the {REFERENCE_NAME} implementation"
        ))
    if identity.role != "implementation" or name != REFERENCE_NAME:
        return GateResult(None, "failed", 1,
                          f"{command} subject: unknown; verified nothing; check ckeletin-project.toml")
    code, message = _check_declarations(root)
    if command == "release":
        message = f"release subject: {name}; " + (f"refused: {message}" if code else "conform passed")
    return GateResult(name, "failed" if code else "checked", code, message)


def run_conform(root: Path) -> tuple[int, str]:
    result = evaluate(root, "conform")
    return result.code, result.message


def _check_declarations(root: Path) -> tuple[int, str]:
    report, audit, errors = generate(root)
    if errors:
        return 1, "conform refused: " + "; ".join(errors)
    unmet = [key for key, claim in CLAIMS.items() if claim.get("status") != "declared"]
    if unmet:
        return 1, "conform refused: unmet requirements " + ", ".join(sorted(unmet))
    report_path = root / "conformance-report.json"
    audit_path = root / "ENFORCEMENT.md"
    disk_report = report_path.read_text(encoding="utf-8") if report_path.is_file() else ""
    disk_audit = audit_path.read_text(encoding="utf-8") if audit_path.is_file() else ""
    if disk_report != report or disk_audit != audit:
        return 1, "conform drift: conformance-report.json or ENFORCEMENT.md does not match the mapping"
    return 0, f"conform subject: {REFERENCE_NAME}; declaration checks passed. Execution and human review are recorded separately."


def write_outputs(root: Path) -> list[str]:
    if not is_reference(root):
        return []
    report, audit, errors = generate(root)
    if errors:
        return errors
    (root / "conformance-report.json").write_text(report, encoding="utf-8")
    (root / "ENFORCEMENT.md").write_text(audit, encoding="utf-8")
    return []


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    root = Path.cwd()
    if "--write" in args and is_reference(root):
        errors = write_outputs(root)
        if errors:
            print("conform refused: " + "; ".join(errors), file=sys.stderr)
            return 1
        print("wrote conformance-report.json and ENFORCEMENT.md")
        return 0
    code, message = run_conform(root)
    print(message)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
