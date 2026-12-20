"""Conformance subject. A derived project is told that nothing was verified."""

from __future__ import annotations

from framework.config import Settings
from framework.conform import evaluate
from framework.output import render


def run(settings: Settings, ns=None) -> int:
    result = evaluate(settings.root, "conform")
    return render(
        command="conform",
        data={"message": result.message, **result.details()},
        text=f"{result.message}\n",
        settings=settings,
        error=("conform", result.message) if result.code else None,
        error_details=result.details() if result.code else None,
    )
