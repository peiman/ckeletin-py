"""AGENTS.md is the universal guide and does not carry provider instructions."""

from __future__ import annotations

import re
from pathlib import Path

PROVIDERS = ("Claude", "Gemini", "Copilot", "ChatGPT", "Anthropic", "OpenAI", "Cursor")
CROSS_REFERENCE = re.compile(r"CLAUDE\.md|GEMINI\.md|\.cursorrules|copilot-instructions\.md", re.I)
GUIDES = ("CLAUDE.md", "GEMINI.md", ".cursorrules", ".github/copilot-instructions.md")
DEFINITION = re.compile(r"^ {0,3}\[([^\]\n]+)\]:[ \t]*<?([^>\s]+)", re.M)
LINK = re.compile(r"\[([^\]\n]*)\](?:\([ \t]*<?([^>\s)]*)|\[([^\]\n]*)\])|^\s*@(\S+)", re.M)


def _broken_pointer(text: str, expected: str) -> bool:
    """Check direct links, reference links and imports. Leave other citations for review."""
    if "AGENTS.md" not in text:
        return True
    text = re.sub(r"<!--.*?-->|```.*?```|~~~.*?~~~", "", text, flags=re.S)
    refs = {}
    for key, destination in DEFINITION.findall(text):
        refs.setdefault(key.casefold(), destination)
    for match in LINK.finditer(text):
        label, target, key, imported = match.groups()
        if key is not None:
            target = refs.get((key or label).casefold(), "")
        file = (imported or target).partition("#")[0]
        if "://" in file or file.startswith("//"):
            continue
        if (label or "").strip("`") == "AGENTS.md" or file.rsplit("/", 1)[-1] == "AGENTS.md":
            if file.removeprefix("./") != expected:
                return True
    return False


def find_agent_violations(root: Path) -> list[str]:
    path = root / "AGENTS.md"
    violations: list[str] = []
    if not path.is_file():
        return ["AGENTS.md is missing"]
    text = path.read_text(encoding="utf-8")
    for label in ("Purpose", "Directory", "Commands", "Conventions", "Troubleshoot"):
        if label.lower() not in text.lower():
            violations.append(f"AGENTS.md is missing a {label} section")
    for number, line in enumerate(text.splitlines(), start=1):
        if CROSS_REFERENCE.search(line):
            continue
        for provider in PROVIDERS:
            if provider.lower() in line.lower():
                violations.append(f"AGENTS.md:{number}: provider instruction mentions {provider}")
                break
    for name in GUIDES:
        provider = root / name
        expected = "../AGENTS.md" if provider.parent != root else "AGENTS.md"
        if provider.is_file() and _broken_pointer(provider.read_text(encoding="utf-8"), expected):
            violations.append(f"{name} does not reference AGENTS.md")
    return violations
