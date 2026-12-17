"""Tests inject dependencies. A mock-generation framework is a violation."""

from __future__ import annotations

import ast
from pathlib import Path

from framework.walk import python_files

FORBIDDEN_MODULES = ("unittest.mock", "pytest_mock")


def _forbidden(module: str) -> bool:
    return any(module == name or module.startswith(name + ".") for name in FORBIDDEN_MODULES)


def _mock_import(node: ast.AST) -> bool:
    if isinstance(node, ast.Import):
        return any(_forbidden(alias.name) for alias in node.names)
    if isinstance(node, ast.ImportFrom) and not node.level and node.module:
        return _forbidden(node.module) or (
            node.module == "unittest" and any(alias.name == "mock" for alias in node.names)
        )
    return False


def find_mock_violations(root: Path) -> list[str]:
    violations: list[str] = []
    for path in python_files(root, "tests"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        rel = path.relative_to(root).as_posix()
        for node in ast.walk(tree):
            if _mock_import(node):
                violations.append(f"{rel}:{node.lineno}: mock framework import")
    return violations
