"""Three streams: data on stdout, status on stderr, audit in the log file.

The user-facing write happens before the shadow-log write. Opening the log
file is initialization: if that fails, the command returns an error and does
not claim success.
"""

from __future__ import annotations

import json
import os
import sys
from contextlib import closing, suppress
from datetime import datetime, timezone
from pathlib import Path
from typing import TextIO

from framework.config import KEY_APP_LOG_FILE, KEY_APP_OUTPUT_FORMAT, Settings


def write_status(text: str, err: TextIO | None = None) -> None:
    """Status text belongs on stderr. Commands use this instead of writing the stream."""
    (sys.stderr if err is None else err).write(text)


def _envelope(command: str, data, error: dict | None) -> dict:
    return {
        "status": "error" if error else "success",
        "command": command,
        "data": None if error else data,
        "error": error,
    }


def _write_user(text: str, blob: dict, settings: Settings, out: TextIO, err: TextIO) -> None:
    if settings.value(KEY_APP_OUTPUT_FORMAT) == "json":
        text = json.dumps(blob, sort_keys=True) + "\n"
    elif blob["status"] == "error":
        out = err
        text = blob["error"]["message"] + "\n"
    if out.write(text) != len(text):
        raise OSError("incomplete user output")
    out.flush()


def _open_log(path: str, flags: int) -> int:
    # Restrict access at creation, before the first byte can be read.
    return os.open(path, flags, 0o600)


def _open_private_log(path: str, flags: int) -> int:
    fd = _open_log(path, flags | getattr(os, "O_NOFOLLOW", 0))
    try:
        if os.name == "posix" and os.fstat(fd).st_mode & 0o077:
            raise PermissionError("default audit file is accessible to other users")
        return fd
    except BaseException:
        os.close(fd)
        raise


def _audit_failure(err: TextIO, exc: OSError) -> int:
    try:
        err.write(f"audit log incomplete after output: {exc.strerror or exc}. "
                  "Check the command result before retrying.\n")
        err.flush()
    except OSError:
        pass
    return 1


def render(
    *,
    command: str,
    data,
    text: str,
    settings: Settings,
    error: tuple[str, str] | None = None,
    error_details: dict | None = None,
    out: TextIO | None = None,
    err: TextIO | None = None,
    opener=None,
) -> int:
    out = sys.stdout if out is None else out
    err = sys.stderr if err is None else err
    try:
        log_path = settings.root / settings.value(KEY_APP_LOG_FILE)
        if settings.audit_app and (log_path.parent.is_symlink() or log_path.parent.parent.is_symlink()):
            raise PermissionError("linked default audit directory")
        log_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if opener is None:
            handle = open(log_path, "a", encoding="utf-8",
                          opener=_open_private_log if settings.audit_app else _open_log)
        else:
            handle = opener("a", encoding="utf-8")
    except (OSError, ValueError, RuntimeError) as exc:
        failure = {"code": "audit_log", "message": f"audit log: {getattr(exc, 'strerror', None) or exc}", "details": None}
        blob = _envelope(command, None, failure)
        try:
            _write_user("", blob, settings, out, err)
        except OSError:
            pass
        return 1

    err_obj = None if error is None else {"code": error[0], "message": error[1], "details": error_details}
    blob = _envelope(command, data, err_obj)
    try:
        _write_user(text, blob, settings, out, err)
    except OSError:
        with suppress(OSError):
            handle.close()
        return 1
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "command": command,
        "level": "error" if err_obj else "info",
        "data": blob["data"],
        "error": blob["error"],
        "rendered": text if err_obj is None else err_obj["message"],
    }
    try:
        with closing(handle):
            line = json.dumps(record, sort_keys=True) + "\n"
            if handle.write(line) != len(line):
                raise OSError("incomplete audit write")
    except OSError as exc:
        return _audit_failure(err, exc)
    return 0 if err_obj is None else 1
