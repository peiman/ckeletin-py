"""Cross-check the reference gate, a new consumer and isolated previews."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from framework.conform import write_outputs
from framework.mapping import CLAIMS
from framework.project import is_reference
from framework.release import release_gate
from framework.scaffold import init_project
from framework.update import perform
from tests.support import ROOT, commit_all, copy_project, git_init, run
from tests.test_update_flow import base_pair


class HardeningTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)

    def test_synchronized_unmet_claim_blocks_release(self) -> None:
        root = self.work / "reference"
        copy_project(root)
        (root / "ckeletin-project.toml").write_text('role = "implementation"\nname = "ckeletin-py"\n')
        claim = CLAIMS["CKSPEC-OUT-002"]
        self.addCleanup(claim.__setitem__, "status", claim["status"])
        claim["status"] = "not-met"
        self.assertEqual(write_outputs(root), [])
        code, message = release_gate(root)
        self.assertNotEqual(code, 0)
        self.assertIn("CKSPEC-OUT-002", message)

    def test_preview_keeps_all_consumer_files(self) -> None:
        project, upstream = base_pair(self.work)
        markers = []
        for name in ("baseline", "candidate", "old", "next"):
            path = project / f".framework-{name}" / "mine"
            path.parent.mkdir()
            path.write_text("custom")
            markers.append(path)
        tracked = project / "framework" / "marker.py"
        tracked.chmod(0o755)
        commit_all(project, "consumer files")
        for options in ({"dry_run": True}, {"compatibility": True}, {}):
            result = perform(project, upstream, **options)
            self.assertFalse(result.stopped, result.message)
            self.assertTrue(all(path.is_file() and path.read_text() == "custom" for path in markers))
            if not result.kept:
                self.assertTrue(os.access(tracked, os.X_OK))

    def test_bad_candidate_fails_compatibility(self) -> None:
        project, upstream = base_pair(self.work)
        (upstream / "framework" / "marker.py").write_text("invalid(\n")
        commit_all(upstream, "broken")
        self.assertTrue(perform(project, upstream, compatibility=True).stopped)
        self.assertTrue(perform(project, upstream).stopped)
        self.assertEqual((project / "framework" / "marker.py").read_text(), "base\n")

    def test_bad_config_and_stopped_update_are_json_errors(self) -> None:
        dest = self.work / "demo"
        init_project(ROOT, dest, "demo")
        (dest / "bad.toml").write_text("[bad\n")
        marker = dest / ".framework-baseline" / "mine"
        marker.parent.mkdir()
        marker.write_text("preserve")
        for command, args in (
            ("hello", ["--config", "bad.toml", "hello"]),
            ("update", ["update", "--upstream", str(self.work), "--dry-run"]),
        ):
            proc = run([sys.executable, "-m", "app", "--output", "json", *args], dest)
            self.assertNotEqual(proc.returncode, 0)
            envelope = json.loads(proc.stdout)
            self.assertEqual(envelope["command"], command)
            self.assertEqual(envelope["status"], "error")
            self.assertIsNone(envelope["data"])
        self.assertEqual(marker.read_text(), "preserve")

    def test_new_project_owns_its_name_and_evidence(self) -> None:
        dest = self.work / "demo"
        init_project(ROOT, dest, "demo")
        self.assertEqual(write_outputs(dest), [])
        self.assertFalse((dest / "conformance-report.json").exists())
        self.assertFalse((dest / "ENFORCEMENT.md").exists())
        proc = run([sys.executable, "-m", "app", "--output", "json", "catalog"], dest)
        data = json.loads(proc.stdout)["data"]
        self.assertEqual(data["name"], "demo")
        update = next(c for c in data["commands"] if c["name"] == "update")
        self.assertTrue(next(f for f in update["flags"] if f["long"] == "upstream")["required"])

    def test_new_project_can_update_from_untagged_source(self) -> None:
        source, dest = self.work / "source", self.work / "demo"
        copy_project(source)
        git_init(source)
        commit_all(source, "source")
        init_project(source, dest, "demo")
        git_init(dest)
        commit_all(dest, "init")
        for version in ("0.2.0", "0.3.0"):
            (source / "framework" / "VERSION").write_text(version + "\n")
            commit_all(source, "next")
            result = perform(dest, source)
            self.assertTrue(result.kept, result.message)
            self.assertEqual(result.after, version)
            commit_all(dest, "updated")

    def test_init_command_refuses_existing_work(self) -> None:
        dest = self.work / "demo"
        command = [sys.executable, "-m", "framework.scaffold", str(dest)]
        self.assertEqual(run(command, ROOT).returncode, 0)
        self.assertTrue((dest / "app" / "__main__.py").is_file())
        (dest / "README.md").write_text("mine")
        self.assertNotEqual(run(command, ROOT).returncode, 0)
        self.assertEqual((dest / "README.md").read_text(), "mine")

    def test_deleted_import_record_stops_update_even_with_valid_tag(self) -> None:
        project, upstream = base_pair(self.work)
        pin = project / ".ckeletin-imported"
        pin.write_text("v0.1.0")
        commit_all(project, "record import")
        pin.unlink()
        self.assertTrue(perform(project, upstream).stopped)
        self.assertFalse(pin.exists())

    def test_same_revision_keeps_the_installed_tree(self) -> None:
        project, upstream = base_pair(self.work)
        self.assertTrue(perform(project, upstream).kept)
        commit_all(project, "reviewed update")
        paths = [project / "framework", project / ".ckeletin-imported"]
        original = [path.stat() for path in paths]
        replay = perform(project, upstream)
        self.assertFalse(replay.stopped, replay.message)
        self.assertFalse(replay.kept, replay.message)
        self.assertEqual(replay.before, replay.after)
        self.assertEqual(replay.message, "already up to date")
        self.assertEqual(replay.as_dict()["target_revision"], paths[1].read_text().strip())
        for path, saved in zip(paths, original, strict=True):
            self.assertTrue(os.path.samestat(saved, path.stat()))

    def test_pr_uses_the_candidate_commit(self) -> None:
        if not is_reference(ROOT):
            self.skipTest("derived applications own their own CI")
        workflow = (ROOT / ".github/workflows/consumer.yml").read_text()
        self.assertIn("pull_request:", workflow)
        native, consumer = workflow.split("\n  consumer:\n")
        for value in ("windows-latest", "macos-latest", "suite: native", "pull_request.head.sha"):
            self.assertIn(value, native)
        self.assertIn("needs: native", consumer)
        self.assertIn("needs.native.result != 'success'", consumer)
        runner = "peiman/ckeletin/.github/actions/consumer@"
        self.assertEqual(native.split(runner)[1][:40], consumer.split(runner)[1][:40])
        self.assertIn("ref: ${{ github.event.pull_request.head.sha || github.sha }}", workflow)
        self.assertIn("persist-credentials: false", workflow)
        self.assertRegex(workflow, r"(?m)^ +- uses: peiman/ckeletin/\.github/actions/consumer@[0-9a-f]{40}$")
