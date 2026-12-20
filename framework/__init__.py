"""Framework tree. An update replaces this directory and leaves app/ alone."""

import sys

MINIMUM_PYTHON = (3, 11)
PYTHON_REQUIREMENT = f"Python {MINIMUM_PYTHON[0]}.{MINIMUM_PYTHON[1]} or newer"


def require_python(*, cli: bool = False) -> None:
    """Check before loading tomllib or the development tools."""
    if sys.version_info[:2] < MINIMUM_PYTHON:
        reason = f"ckeletin-py requires {PYTHON_REQUIREMENT}. Found Python {sys.version.split()[0]}."
        if cli:
            raise SystemExit(reason)
        raise ImportError(reason)
