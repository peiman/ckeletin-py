"""Renderer streams, envelope, and audit order."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from io import StringIO
from pathlib import Path

from framework.config import load
from framework.output import render
from framework.scaffold import init_project
from tests.support import ROOT, run


class OutputTest(unittest.TestCase):
    def test_falsey_opener_is_used(self) -> None:
        class Denied:
            called = False

            def __bool__(self):
                return False

            def __call__(self, mode, *, encoding):
                self.called = True
                raise OSError("denied by opener")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out, err = StringIO(), StringIO()
            opener = Denied()
            code = render(
                command="hello", data={}, text="hello", settings=load(root),
                out=out, err=err, opener=opener,
            )
            self.assertTrue(opener.called)
            self.assertEqual(code, 1)
            self.assertIn("denied by opener", err.getvalue())
            self.assertEqual(out.getvalue(), "")
            self.assertFalse((root / "logs" / "app.log").exists())

    def test_text_success_splits_the_streams(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out, err = StringIO(), StringIO()
            code = render(
                command="hello",
                data={"message": "hello"},
                text="hello\n",
                settings=load(root),
                out=out,
                err=err,
            )
            self.assertEqual(code, 0)
            self.assertEqual(out.getvalue(), "hello\n")
            self.assertEqual(err.getvalue(), "")
            record = json.loads((root / "logs" / "app.log").read_text(encoding="utf-8"))
        self.assertEqual(record["level"], "info")
        self.assertEqual(record["rendered"], "hello\n")
        self.assertEqual(record["data"], {"message": "hello"})

    def test_json_envelope_keeps_nulls(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out, err = StringIO(), StringIO()
            render(
                command="hello",
                data={"message": "hello"},
                text="hello\n",
                settings=load(root, output="json"),
                out=out,
                err=err,
            )
            payload = json.loads(out.getvalue())
            self.assertEqual(set(payload), {"command", "data", "error", "status"})
            self.assertIsNone(payload["error"])
            self.assertEqual(err.getvalue(), "")
            out, err = StringIO(), StringIO()
            code = render(
                command="hello",
                data={"message": "hello"},
                text="hello\n",
                settings=load(root, output="json"),
                error=("nope", "bad"),
                out=out,
                err=err,
            )
            payload = json.loads(out.getvalue())
            audit = (root / "logs" / "app.log").read_text(encoding="utf-8").splitlines()
            self.assertEqual(json.loads(audit[-1])["error"], payload["error"])
        self.assertEqual(code, 1)
        self.assertIsNone(payload["data"])
        self.assertEqual(payload["error"], {"code": "nope", "message": "bad", "details": None})
        self.assertEqual(err.getvalue(), "")

    def test_text_error_uses_stderr(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out, err = StringIO(), StringIO()
            code = render(
                command="hello",
                data={"message": "hello"},
                text="hello\n",
                settings=load(Path(tmp)),
                error=("nope", "bad"),
                out=out,
                err=err,
            )
        self.assertEqual(code, 1)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(err.getvalue(), "bad\n")

    def test_audit_write_follows_the_user_write(self) -> None:
        events: list[str] = []

        class Out(StringIO):
            def write(self, text: str) -> int:
                events.append("user")
                return super().write(text)

        class Handle(StringIO):
            def write(self, text: str) -> int:
                events.append("log")
                return super().write(text)

        def opener(mode: str, encoding: str = "utf-8") -> Handle:
            return Handle()

        with tempfile.TemporaryDirectory() as tmp:
            render(
                command="hello",
                data={"message": "hello"},
                text="hello\n",
                settings=load(Path(tmp)),
                out=Out(),
                opener=opener,
            )
        self.assertLess(events.index("user"), events.index("log"))

    def test_audit_init_failure_is_an_error(self) -> None:
        def opener(mode: str, encoding: str = "utf-8") -> StringIO:
            raise OSError(13, "Permission denied")

        with tempfile.TemporaryDirectory() as tmp:
            out, err = StringIO(), StringIO()
            code = render(
                command="hello",
                data={"message": "hello"},
                text="hello\n",
                settings=load(Path(tmp)),
                out=out,
                err=err,
                opener=opener,
            )
        self.assertEqual(code, 1)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("audit log", err.getvalue())

    def test_short_write_never_claims_delivery(self) -> None:
        class Short(StringIO):
            def write(self, text: str) -> int:
                return super().write(text[:1])

        for mode in ("text", "json"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                code = render(command="hello", data={}, text="hello", settings=load(root, output=mode), out=Short())
                self.assertNotEqual(code, 0)
                self.assertEqual((root / "logs" / "app.log").read_bytes(), b"")

    def test_user_write_failure_does_not_log(self) -> None:
        class Boom(StringIO):
            def write(self, text: str) -> int:
                raise OSError("disk")

        written: list[str] = []

        class Handle:
            def write(self, text: str) -> int:
                written.append(text)
                return len(text)

            def close(self) -> None:
                return None

        def opener(mode: str, encoding: str = "utf-8") -> Handle:
            return Handle()

        with tempfile.TemporaryDirectory() as tmp:
            code = render(
                command="hello",
                data={"message": "hello"},
                text="hello\n",
                settings=load(Path(tmp)),
                out=Boom(),
                opener=opener,
            )
        self.assertEqual(code, 1)
        self.assertEqual(written, [])

    def test_user_flush_failure_does_not_log_success(self) -> None:
        class Buffered(StringIO):
            def flush(self) -> None:
                raise BrokenPipeError("consumer closed")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code = render(command="hello", data={"message": "hello"},
                          text="hello", settings=load(root), out=Buffered())
            self.assertNotEqual(code, 0)
            self.assertFalse(any(p.read_bytes() for p in root.rglob("*.log")))

    def test_bad_config_preserves_environment_mode_and_flag_precedence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "cedar"
            init_project(ROOT, project, "cedar")
            (project / "ckeletin-project.toml").write_text('name = "cedar"\nenv_prefix = "CEDAR_"\n')
            (root / "bad.toml").write_text("[broken", encoding="utf-8")
            for env_mode, flags, expected in [
                ("json", [], "json"),
                ("json", ["--output", "text"], "text"),
                ("text", ["--output", "json"], "json"),
            ]:
                with self.subTest(env_mode=env_mode, flags=flags):
                    env = {**os.environ, "PYTHONPATH": str(project), "CEDAR_APP_OUTPUT_FORMAT": env_mode,
                           "CEDAR_APP_LOG_FILE": "error.log", "CKELETIN_APP_LOG_FILE": "other.log"}
                    result = run([sys.executable, "-m", "app", *flags, "--config", "bad.toml", "hello"], root, env)
                    self.assertEqual(result.returncode, 2)
                    if expected == "json":
                        self.assertEqual(result.stderr, "")
                        body = json.loads(result.stdout)
                        self.assertEqual((body["status"], body["command"]), ("error", "hello"))
                        self.assertEqual(body["error"]["code"], "config")
                    else:
                        self.assertEqual(result.stdout, "")
                        self.assertTrue(result.stderr)
            self.assertEqual(len((root / "error.log").read_text().splitlines()), 3)
            self.assertFalse((root / "logs").exists())

    def test_flag_beats_config(self) -> None:
        env = os.environ.copy()
        env["PYTHONPATH"] = str(ROOT)
        env["CKELETIN_APP_OUTPUT_FORMAT"] = "json"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "opt.toml").write_text(
                '[options]\n"app.output_format" = "json"\napp.message = "hello"\n',
                encoding="utf-8",
            )
            text = run(
                [sys.executable, "-m", "app", "--output", "text", "--config", "opt.toml", "hello"],
                root,
                env,
            )
            data = run(
                [sys.executable, "-m", "app", "--output", "json", "--config", "opt.toml", "hello"],
                root,
                env,
            )
        self.assertEqual(text.returncode, 0, text.stderr)
        self.assertEqual(text.stdout, "hello\n")
        payload = json.loads(data.stdout)
        self.assertEqual(payload["data"]["message"], "hello")
        self.assertIsNone(payload["error"])


if __name__ == "__main__":
    unittest.main()
