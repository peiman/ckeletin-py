"""Project identity. The file lives outside the framework tree."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from framework import require_python

require_python()

import tomllib

REFERENCE_NAME = "ckeletin-py"


@dataclass(frozen=True)
class Identity:
    role: str
    name: str


def read_identity(root: Path) -> Identity:
    path = root / "ckeletin-project.toml"
    if not path.is_file():
        return Identity("", "")
    loaded = tomllib.loads(path.read_text(encoding="utf-8"))
    role, name = loaded.get("role"), loaded.get("name")
    return Identity(role if isinstance(role, str) else "", name if isinstance(name, str) else "")


def is_reference(root: Path) -> bool:
    identity = read_identity(root)
    return identity.role == "implementation" and identity.name == REFERENCE_NAME
