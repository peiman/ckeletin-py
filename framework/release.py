"""Release gate. The subject of a green result is part of the result."""

from __future__ import annotations

from pathlib import Path

from framework import require_python

require_python(cli=__name__ == "__main__")

from framework.conform import evaluate


def release_gate(root: Path) -> tuple[int, str]:
    result = evaluate(root, "release")
    return result.code, result.message


def main(argv: list[str] | None = None) -> int:
    code, message = release_gate(Path.cwd())
    print(message)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
