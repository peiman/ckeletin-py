"""Check the interpreter before installing any dependencies."""

import sys

from framework import PYTHON_REQUIREMENT, require_python

if __name__ == "__main__":
    require_python(cli=True)
    if len(sys.argv) != 1:
        raise SystemExit("usage: python -m framework")
    print(f"Python {sys.version.split()[0]} meets the requirement for {PYTHON_REQUIREMENT}.")
