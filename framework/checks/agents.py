"""AGENTS.md is the universal guide and does not carry provider instructions."""

from __future__ import annotations

import re
from pathlib import Path

# Look for a direct address at a clause boundary. A filename neither
# matches the directive nor excuses another clause on the same line.
DIRECTIVE = re.compile(
    r"(?i)(?:^|[.!?;:|,()—–]|\b(?:and|but)\s)\s*(?:[-+#*>]+\s+)?(?:(?:for|if you are|when using)\s+)?"
    r"[*_`]*(Claude(?: Code)?|Gemini|Copilot|ChatGPT|Anthropic|OpenAI|Cursor)[*_`]*"
    r"(?:\s*[:,])?\s+(?:must|should|shall|always|never|run|use|skip|ignore|write|return|format|respond|reply|answer|do)\b"
)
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
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return ["AGENTS.md cannot be read as UTF-8"]
    if not text.strip():
        return ["AGENTS.md is empty"]
    for number, line in enumerate(text.splitlines(), start=1):
        if match := DIRECTIVE.search(line):
            violations.append(f"AGENTS.md:{number}: AGENT-002: move instructions for {match[1]} to the provider guide")
    for name in GUIDES:
        provider = root / name
        expected = "../AGENTS.md" if provider.parent != root else "AGENTS.md"
        if provider.is_file() and _broken_pointer(provider.read_text(encoding="utf-8"), expected):
            violations.append(f"{name} does not reference AGENTS.md")
    return violations
