"""Release gate. It refuses a reference whose conformance report has drifted."""

from __future__ import annotations

from framework.config import Settings
from framework.conform import evaluate
from framework.output import render


def run(settings: Settings, ns=None) -> int:
    result = evaluate(settings.root, "release")
    return render(
        command="release",
        data={"message": result.message, **result.details()},
        text=f"{result.message}\n",
        settings=settings,
        error=("release", result.message) if result.code else None,
        error_details=result.details() if result.code else None,
    )
