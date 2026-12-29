"""Framework update: stop, dry run, discard, and restore."""

from __future__ import annotations

import os
import sys
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from framework.update import REWRITTEN_NAMES, _check_candidate, perform, replace_framework, tree_diff
from framework.scaffold import init_project
from tests.support import commit_all, copy_project, git_init, run, temporary_env


def base_pair(tmp: Path) -> tuple[Path, Path]:
    upstream = tmp / "up"
    project = tmp / "proj"
    framework = upstream / "framework"
    framework.mkdir(parents=True)
    (framework / "VERSION").write_text("0.1.0\n", encoding="utf-8")
    (framework / "marker.py").write_text("base\n", encoding="utf-8")
    git_init(upstream)
    commit_all(upstream, "base")
    subprocess.run(["git", "-C", str(upstream), "tag", "v0.1.0"], check=True, capture_output=True)
    shutil.copytree(framework, project / "framework")
    (project / "app").mkdir()
    (project / "app" / "keep.py").write_text("keep\n", encoding="utf-8")
    git_init(project)
    commit_all(project, "project")
    (framework / "VERSION").write_text("0.2.0\n", encoding="utf-8")
    (framework / "marker.py").write_text("new\n", encoding="utf-8")
    commit_all(upstream, "next")
    return project, upstream


def full_candidate(upstream: Path) -> None:
    source = Path(__file__).resolve().parents[1] / "framework"
    shutil.copytree(source, upstream / "framework", dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    commit_all(upstream, "full framework")


class UpdateFlowTest(unittest.TestCase):
    def test_generated_guides_walk_through_a_repeatable_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            upstream, project = Path(tmp) / "up", Path(tmp) / "demo"
            copy_project(upstream)
            git_init(upstream)
            commit_all(upstream, "baseline")
            init_project(upstream, project, "demo")
            git_init(project)
            commit_all(project, "new project")
            marker = "framework/updated.py"
            (upstream / marker).write_text("# new revision\n", encoding="utf-8")
            commit_all(upstream, "same version, different revision")
            revision = run(["git", "rev-parse", "HEAD"], upstream).stdout.strip()

            command = "python -m app update --upstream PATH --ref REVISION"
            steps = [command + " --dry-run", command + " --check", command]
            for guide in ("README.md", "AGENTS.md"):
                text = (project / guide).read_text(encoding="utf-8")
                self.assertEqual([line for line in text.splitlines()
                                  if line.startswith("python -m app update")], steps, guide)
                self.assertIn("commit `framework/` and `.ckeletin-imported` together", text)

            def follow(line):
                args = [str(upstream) if a == "PATH" else revision if a == "REVISION" else a
                        for a in line.split()[1:]]
                return run([sys.executable, *args], project)

            record = project / ".ckeletin-imported"
            original = record.read_bytes()
            for step in steps[:2]:
                result = follow(step)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertFalse((project / marker).exists())
                self.assertEqual(record.read_bytes(), original)
            result = follow(steps[2])
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((project / marker).exists())
            self.assertIn(revision, record.read_text(encoding="utf-8"))
            blocked = follow(steps[1])
            self.assertNotEqual(blocked.returncode, 0)
            self.assertIn("local import record", blocked.stdout + blocked.stderr)
            commit_all(project, "upgrade framework and import record")
            repeat = follow(steps[1])
            self.assertEqual(repeat.returncode, 0, repeat.stdout + repeat.stderr)

    def test_preview_refuses_loss_of_prefix_without_project_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            upstream, project = Path(tmp) / "up", Path(tmp) / "demo"
            copy_project(upstream)
            git_init(upstream)
            commit_all(upstream, "baseline")
            init_project(upstream, project, "demo")
            git_init(project)
            config = project / "ckeletin-project.toml"
            config.write_text('env_prefix = "CEDAR_"\n' + config.read_text())
            commit_all(project, "isolate settings")
            registry = upstream / "framework/config.py"
            clean = registry.read_text()
            for body in ('return ENV_PREFIX', 'return "UNRELATED_"'):
                registry.write_text(clean + f"\ndef environment_prefix(project):\n    {body}\n")
                commit_all(upstream, "ignore application prefix")
                result = perform(project, upstream)
                self.assertTrue(result.stopped, result.message)
                self.assertIn("env_prefix", result.message)
            registry.write_text(clean + "\n# compatible revision\n")
            commit_all(upstream, "honor application prefix")
            result = perform(project, upstream)
            self.assertTrue(result.kept, result.message)

    def test_project_option_survives_preview_and_real_update(self):
        with tempfile.TemporaryDirectory() as tmp, temporary_env(CKELETIN_APP_REGION=None):
            upstream, project = Path(tmp) / "up", Path(tmp) / "demo"
            copy_project(upstream)
            git_init(upstream)
            commit_all(upstream, "baseline")
            init_project(upstream, project, "demo")
            config = project / "ckeletin-project.toml"
            with config.open("a", encoding="utf-8") as handle:
                handle.write('\n[project_options]\napp.region = "north"\n')
            # The default gate runs catalog. Only hello needs this setting.
            entry = project / "app/commands/hello.py"
            entry.write_text(
                'from framework.output import render\n'
                'def run(settings, ns):\n'
                '    region = settings.value("app.region")\n'
                '    return render(command="hello", data=region, text=region, settings=settings)\n',
                encoding="utf-8",
            )
            git_init(project)
            commit_all(project, "read the project option")
            pin = project / ".ckeletin-imported"
            original = pin.read_bytes()
            protected = (config.read_bytes(), entry.read_bytes())
            # A future framework claiming our name must fail before installation.
            registry = upstream / "framework/config.py"
            clean = registry.read_bytes()
            with registry.open("a", encoding="utf-8") as handle:
                handle.write('\nREGISTRY["app.region"] = "conflict"\n')
            commit_all(upstream, "claim the project key")
            for preview in (True, False):
                refusal = perform(project, upstream, compatibility=preview)
                self.assertTrue(refusal.stopped)
                self.assertIn("framework option app.region", refusal.message)
                self.assertEqual(pin.read_bytes(), original)
                self.assertEqual((project / "framework/config.py").read_bytes(), clean)
            # An older candidate can load the file yet silently ignore the table.
            registry.write_bytes(clean + b'\n_original = load\n'
                                 b'def load(*args, **kwargs):\n'
                                 b'    result = _original(*args, **kwargs)\n'
                                 b'    result.values.pop("app.region", None)\n'
                                 b'    return result\n')
            commit_all(upstream, "ignore application options")
            refusal = perform(project, upstream)
            self.assertTrue(refusal.stopped, refusal.message)
            self.assertIn("app.region", refusal.message)
            self.assertEqual(pin.read_bytes(), original)
            registry.write_bytes(clean)
            marker = upstream / "framework/updated.py"
            marker.write_text("# new revision\n", encoding="utf-8")
            commit_all(upstream, "next framework")
            for stage in ("baseline", "preview", "install"):
                with self.subTest(stage=stage):
                    if stage != "baseline":
                        result = perform(project, upstream, compatibility=stage == "preview")
                        self.assertFalse(result.stopped, result.message)
                        self.assertEqual(result.kept, stage == "install")
                    self.assertEqual((project / "framework/updated.py").exists(), stage == "install")
                    self.assertEqual(pin.read_bytes() == original, stage != "install")
                    self.assertEqual((config.read_bytes(), entry.read_bytes()), protected)
                    command = run([sys.executable, "-m", "app", "--output", "text", "hello"], project)
                    self.assertEqual(command.returncode, 0, command.stderr)
                    self.assertEqual(command.stdout.strip(), "north")

    def test_reference_cannot_import_even_a_valid_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            identity = project / "ckeletin-project.toml"
            identity.write_text('role = "implementation"\nname = "ckeletin-py"\n')
            for options in ({}, {"discard": True}, {"compatibility": True}, {"dry_run": True}):
                result = perform(project, upstream, **options)
                self.assertTrue(result.stopped)
                self.assertIn("reference", result.message)
                self.assertFalse((project / ".ckeletin-imported").exists())
                self.assertEqual((project / "framework/marker.py").read_text(), "base\n")
            identity.write_text('role = "derived"\nname = "ckeletin-py"\n')
            self.assertTrue(perform(project, upstream).kept)

    def test_dry_run_cannot_silently_skip_a_requested_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            result = perform(project, upstream, dry_run=True, compatibility=True)
            self.assertTrue(result.stopped)
            self.assertIn("--dry-run", result.message)
            self.assertIn("--check", result.message)
            self.assertFalse((project / ".ckeletin-imported").exists())

    def test_runtime_update_keeps_checks_external_and_protects_the_installed_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            full_candidate(upstream)
            (project / "src").mkdir()
            (project / "src/service.py").write_text(
                "from framework import output, config, project, buildinfo\n"
                "from pathlib import Path\n"
                "assert Path(output.__file__).resolve().parent == Path.cwd() / 'framework'\n"
                "assert not Path('framework/checks').exists()\n"
            )
            config = project / "ckeletin-project.toml"
            settings = '[compatibility]\nsource = "src"\nmodule = "service"\n'
            config.write_text(settings + 'installation = "runtime"\n')
            local = project / "framework"
            pin = project / ".ckeletin-imported"
            dry = perform(project, upstream, dry_run=True)
            self.assertIn("full -> runtime", dry.message)
            preview = perform(project, upstream, compatibility=True)
            self.assertFalse(preview.stopped, preview.message)
            self.assertIn("runtime", preview.message)
            self.assertFalse(pin.exists())
            self.assertTrue((local / "marker.py").exists())
            result = perform(project, upstream)
            self.assertTrue(result.kept, result.message)
            self.assertEqual({p.name for p in local.iterdir()},
                             {"VERSION", "__init__.py", "config.py", "output.py", "buildinfo.py", "project.py"})
            self.assertTrue(pin.read_text().startswith("runtime-v1:"))
            # Load the installed services without site-packages or PYTHONPATH.
            subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-c",
                 "import sys, runpy; sys.path.insert(0, '.'); runpy.run_path('src/service.py')"],
                cwd=project, check=True,
            )
            commit_all(project, "runtime")
            self.assertIn("already up to date", perform(project, upstream).message)
            with (upstream / "framework/output.py").open("a") as out:
                out.write("\n# revised service\n")
            commit_all(upstream, "new service at the same version")
            prior = pin.read_text().strip().removeprefix("runtime-v1:")
            upgraded = perform(project, upstream)
            self.assertTrue(upgraded.kept, upgraded.message)
            self.assertEqual(upgraded.as_dict()["recorded_revision"], prior)
            self.assertEqual(upgraded.before, upgraded.after)
            target = pin.read_text().strip().removeprefix("runtime-v1:")
            self.assertEqual(upgraded.as_dict()["target_revision"], target)
            self.assertIn(target, upgraded.message)
            self.assertIn("# revised service", (local / "output.py").read_text())
            self.assertFalse((local / "checks").exists())
            commit_all(project, "runtime upgrade")
            config.write_text(settings)
            self.assertIn("choose installation", perform(project, upstream).message)
            self.assertNotEqual(replace_framework(project, upstream / "framework"), 0)
            config.write_text(settings + 'installation = "typo"\n')
            self.assertIn("installation", perform(project, upstream).message)
            config.write_text(settings + 'installation = "full"\n')
            (project / "src/service.py").write_text("import framework.checks.layers\n")
            restored = perform(project, upstream)
            self.assertTrue(restored.kept, restored.message)
            self.assertTrue((local / "checks/package.py").is_file())
            self.assertNotIn(":", pin.read_text())
            commit_all(project, "full")
            config.write_text(settings + 'installation = "runtime"\n')
            # A missing consumer dependency must veto switching at the same revision.
            blocked = perform(project, upstream)
            self.assertTrue(blocked.stopped)
            self.assertIn("framework.checks", blocked.message)
            self.assertTrue((local / "checks/package.py").is_file())

    def test_runtime_checks_its_recorded_baseline_before_filtering_the_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            config = project / "ckeletin-project.toml"
            config.write_text('[compatibility]\nsource = "app"\nmodule = "app"\ninstallation = "runtime"\n')
            (project / "app/__main__.py").write_text("import framework.output\n")
            missing = perform(project, upstream)
            self.assertTrue(missing.stopped)
            self.assertIn("runtime", missing.message)
            full_candidate(upstream)
            local = project / "framework"
            (local / "marker.py").write_text("local\n")
            commit_all(project, "local full change")
            refusal = perform(project, upstream)
            self.assertTrue(refusal.stopped)
            self.assertIn("marker.py", refusal.difference)
            self.assertTrue(perform(project, upstream, discard=True).kept)
            commit_all(project, "runtime")
            (local / "extra.py").touch()
            self.assertIn("uncommitted", perform(project, upstream, discard=True).message)
            (local / "output.py").unlink()
            (local / "config.py").write_text("local\n")
            commit_all(project, "local runtime changes")
            blocked = perform(project, upstream)
            self.assertTrue(blocked.stopped)
            self.assertEqual(blocked.difference.splitlines(), ["config.py", "extra.py", "output.py"])
            self.assertTrue((local / "extra.py").exists())
            pin = project / ".ckeletin-imported"
            pin.write_text("runtime-v1:HEAD\n")
            commit_all(project, "invalid baseline")
            self.assertIn("invalid runtime revision", perform(project, upstream, discard=True).message)

    def test_preview_cannot_borrow_a_package_from_pythonpath(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            other = Path(tmp) / "other"
            other.mkdir()
            (other / "outside_checkout.py").write_text("value = 1\n")
            (project / "app/__main__.py").write_text("import outside_checkout\n")
            before = os.environ.get("PYTHONPATH")
            try:
                os.environ["PYTHONPATH"] = str(other)
                result = perform(project, upstream)
            finally:
                if before is None:
                    del os.environ["PYTHONPATH"]
                else:
                    os.environ["PYTHONPATH"] = before
            self.assertTrue(result.stopped)
            self.assertIn("outside_checkout", result.message)
            self.assertEqual((project / "framework/marker.py").read_text(), "base\n")
            self.assertFalse((project / ".ckeletin-imported").exists())

    def test_named_consumer_runs_against_preview_and_keeps_source(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            shutil.rmtree(project / "app")
            package = project / "src/toolbox"
            package.mkdir(parents=True)
            (package / "__init__.py").touch()
            (project / "ckeletin-project.toml").write_text(
                '[compatibility]\nsource = "src"\nmodule = "toolbox.cli"\nargs = ["list", "two words"]\n'
            )
            entry = package / "cli.py"
            entry.write_text("raise SystemExit('intentional refusal')\n")
            refused = perform(project, upstream, compatibility=True)
            self.assertTrue(refused.stopped)
            self.assertIn("intentional refusal", refused.message)
            content = (
                "import sys, pathlib\n"
                "root = pathlib.Path.cwd()\n"
                "assert pathlib.Path(__file__) == root / 'src/toolbox/cli.py'\n"
                f"assert str(root) != {str(project)!r}\n"
                "assert (root / 'framework/marker.py').read_text() == 'new\\n'\n"
                "assert sys.argv[1:] == ['list', 'two words']\n"
            )
            entry.write_text(content)
            checked = perform(project, upstream, compatibility=True)
            self.assertFalse(checked.stopped, checked.message)
            self.assertEqual((project / "framework/marker.py").read_text(), "base\n")
            applied = perform(project, upstream)
            self.assertTrue(applied.kept, applied.message)
            self.assertEqual(entry.read_text(), content)
            self.assertFalse((project / "app").exists())
            self.assertEqual((project / "framework/marker.py").read_text(), "new\n")

    @unittest.skipUnless(os.name == "posix", "POSIX file permissions")
    def test_preview_preserves_the_executable_policy_and_plain_data(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            (project / "ckeletin-project.toml").write_text(
                '[compatibility]\nsource = "app"\nmodule = "app"\ninputs = ["tools"]\n'
            )
            (project / "app/__main__.py").write_text(
                "import os, subprocess\n"
                "from pathlib import Path\n"
                "assert Path('framework/VERSION').read_text().strip() == '0.2.0'\n"
                "assert not os.access('tools/data', os.X_OK)\n"
                "if os.access('tools/policy', os.X_OK):\n"
                "    subprocess.run(['tools/policy'], check=True)\n"
            )
            policy = project / "tools/policy"
            policy.parent.mkdir()
            policy.write_text("#!/bin/sh\necho 'project veto' >&2\nexit 1\n")
            policy.chmod(0o750)
            data = policy.with_name("data")
            data.write_bytes(policy.read_bytes())
            data.chmod(0o640)
            for preview in (True, False):
                result = perform(project, upstream, compatibility=preview)
                self.assertTrue(result.stopped, result.message)
                self.assertIn("project veto", result.message)
                self.assertEqual((project / "framework/marker.py").read_text(), "base\n")
                self.assertEqual(policy.stat().st_mode & 0o777, 0o750)
                self.assertEqual(data.stat().st_mode & 0o777, 0o640)
            policy.chmod(0o640)
            self.assertTrue(perform(project, upstream).kept)

    def test_preview_uses_only_declared_inputs_from_working_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            shutil.rmtree(project / "app")
            source = project / "src"
            source.mkdir()
            service = upstream / "framework/documents.py"
            service.write_text("def read(page): return page.read_bytes()\n")
            commit_all(upstream, "Add a document reader to the candidate")
            (source / "check_docs.py").write_text(
                "from framework.documents import read\n"
                "from pathlib import Path\n"
                "assert Path('framework/VERSION').read_text().strip() == '0.2.0'\n"
                "assert not Path('private.txt').exists()\n"
                "page = Path('docs/pages/index.md')\n"
                "if read(page) != Path('Release notes.md').read_bytes():\n"
                "    raise SystemExit('outdated index')\n"
                "page.write_bytes(b'changed in preview')\n"
            )
            (project / "ckeletin-project.toml").write_text(
                '[compatibility]\nsource = "src"\nmodule = "check_docs"\n'
                'inputs = ["docs", "Release notes.md"]\n'
            )
            (project / "private.txt").touch()
            page = project / "docs/pages/index.md"
            page.parent.mkdir(parents=True)
            page.write_bytes(b"old")
            (project / "Release notes.md").write_bytes(b"current")
            commit_all(project, "Add consumer documents")
            refused = perform(project, upstream)
            self.assertTrue(refused.stopped)
            self.assertIn("outdated index", refused.message)
            self.assertEqual(page.read_bytes(), b"old")
            page.write_bytes(b"current")
            checked = perform(project, upstream, compatibility=True)
            self.assertFalse(checked.stopped, checked.message)
            self.assertEqual((project / "framework/VERSION").read_text().strip(), "0.1.0")
            self.assertEqual(page.read_bytes(), b"current")
            # A syntactically valid candidate can still fail during the chosen command.
            healthy = service.read_bytes()
            service.write_text("def read(page): raise RuntimeError('reader unavailable')\n")
            commit_all(upstream, "Break the reader at runtime")
            broken = perform(project, upstream)
            self.assertTrue(broken.stopped)
            self.assertIn("reader unavailable", broken.message)
            self.assertEqual((project / "framework/VERSION").read_text().strip(), "0.1.0")
            service.write_bytes(healthy)
            commit_all(upstream, "Restore the reader")
            applied = perform(project, upstream)
            self.assertTrue(applied.kept, applied.message)
            self.assertEqual(page.read_bytes(), b"current")
            self.assertEqual((project / "framework/VERSION").read_text().strip(), "0.2.0")

    def test_repository_gate_blocks_preview_and_replacement(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project, upstream = base_pair(root)
            shutil.rmtree(project / ".git")
            git_init(root)
            (root / "library").mkdir()
            policy = root / "library/policy"
            policy.write_text("reject")
            (root / "rules.txt").write_text("library/policy")
            (root / "unrelated").touch()
            (project / "app/__main__.py").write_text(
                "from pathlib import Path\n"
                "Path('ran').write_text('primary')\n"
            )
            (project / "app/gate.py").write_text(
                "import sys, pathlib\n"
                "here = pathlib.Path.cwd()\n"
                "project = pathlib.Path(__file__).parents[1]\n"
                "assert project.name == 'proj'\n"
                "assert not (here / 'unrelated').exists()\n"
                "assert (project / 'framework/marker.py').read_text() == 'new\\n'\n"
                "if sys.argv[1:] == ['one argument']:\n"
                "    assert here == project and (here / 'ran').read_text() == 'primary'\n"
                "    (here / 'ran').write_text('second')\n"
                "else:\n"
                "    assert project.parent == here and (project / 'ran').read_text() == 'second'\n"
                "    policy = here / (here / sys.argv[1]).read_text()\n"
                "    if policy.read_text() != 'accept': raise SystemExit('repository veto')\n"
                "    policy.write_text('temporary')\n"
                "    (project / 'framework/marker.py').write_text('temporary')\n"
            )
            (project / "ckeletin-project.toml").write_text(
                '[compatibility]\nsource = "app"\nmodule = "app"\n'
                'repository_inputs = ["rules.txt", "library"]\n'
                '[[compatibility.gates]]\nmodule = "app.gate"\nargs = ["one argument"]\n'
                '[[compatibility.gates]]\nmodule = "app.gate"\nargs = ["rules.txt"]\ncwd = "repository"\n'
            )
            commit_all(root, "Consumer and policy")
            self.assertFalse(perform(project, upstream, dry_run=True).stopped)
            for preview in (True, False):
                result = perform(project, upstream, compatibility=preview)
                self.assertTrue(result.stopped)
                self.assertIn("repository veto", result.message)
                self.assertIn("app.gate", result.message)
                self.assertFalse(result.kept)
                self.assertFalse((project / ".ckeletin-imported").exists())
                self.assertEqual((project / "framework/marker.py").read_text(), "base\n")
            policy.write_text("accept")
            checked = perform(project, upstream, compatibility=True)
            self.assertFalse(checked.stopped, checked.message)
            self.assertIn("2 additional gates", checked.message)
            self.assertEqual((project / "framework/marker.py").read_text(), "base\n")
            applied = perform(project, upstream)
            self.assertTrue(applied.kept, applied.message)
            self.assertEqual((project / "framework/marker.py").read_text(), "new\n")
            self.assertEqual(policy.read_text(), "accept")
            self.assertFalse((project / "ran").exists())

    def test_repository_inputs_are_bounded_by_the_checkout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project, upstream = base_pair(root)
            shutil.rmtree(project / ".git")
            git_init(root)
            (root / "alias").symlink_to(project, target_is_directory=True)
            commit_all(root, "Track the installed framework")
            (project / "app/__main__.py").write_text("raise SystemExit('unexpected invocation')\n")
            for inputs in ('["proj"]', '["../other"]', '["alias"]', '["up"]', '["missing"]', '[".git"]'):
                with self.subTest(inputs=inputs):
                    (project / "ckeletin-project.toml").write_text(
                        '[compatibility]\nsource="app"\nmodule="app"\nrepository_inputs=' + inputs
                        + '\n[[compatibility.gates]]\nmodule="app"\ncwd="repository"\n'
                    )
                    result = perform(project, upstream)
                    self.assertTrue(result.stopped)
                    self.assertIn("compatibility", result.message)
                    self.assertNotIn("unexpected invocation", result.message)

    def test_invalid_gate_cannot_fall_back_to_smoke_test(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            (project / "app/__main__.py").write_text("raise SystemExit('unexpected invocation')\n")
            config = project / "ckeletin-project.toml"
            for value in ('gates = "shell"', 'gates = [1]', 'gates = [{}]', 'gates = [{module="app",args="a"}]',
                          'gates = [{module="app",cwd=".."}]', 'gates = [{module="app",command="ignored"}]',
                          'gates = [{module="missing"}]', 'repository_inputs = [".."]',
                          'gates = [{module="app",cwd="repository"}]'):
                with self.subTest(value=value):
                    config.write_text('[compatibility]\nsource = "app"\nmodule = "app"\n' + value)
                    result = perform(project, upstream)
                    self.assertTrue(result.stopped)
                    self.assertIn("compatibility", result.message)
                    self.assertNotIn("unexpected invocation", result.message)
                    self.assertEqual((project / "framework/marker.py").read_text(), "base\n")

    def test_preview_refuses_invalid_inputs_before_running_consumer(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            (project / "app/__main__.py").write_text("raise SystemExit('unexpected invocation')\n")
            docs = project / "docs"
            docs.mkdir()
            (docs / "page").symlink_to(project / "app/keep.py")
            (project / "nested/.git").mkdir(parents=True)
            (project / "alias").symlink_to(docs, target_is_directory=True)
            for value in ('"app"', '[1]', '[""]', '[".."]', '["../up"]', '["/tmp"]', '["C:/tmp"]',
                          '[".git"]', '["app"]', '["framework"]', '["VERSION"]', '["ckeletin-project.toml"]',
                          '["nested"]', '["docs", "Docs"]', '["missing"]', '["alias"]', '["docs"]', '["docs/page"]'):
                with self.subTest(value=value):
                    (project / "ckeletin-project.toml").write_text(
                        '[compatibility]\nsource = "app"\nmodule = "app"\ninputs = ' + value
                    )
                    with tempfile.TemporaryDirectory() as preview:
                        error = _check_candidate(project, Path(preview))
                    self.assertIsNotNone(error)
                    self.assertIn("input", error)
                    self.assertNotIn("unexpected invocation", error)
                    self.assertEqual((project / "framework/VERSION").read_text().strip(), "0.1.0")
                    self.assertFalse((project / ".ckeletin-imported").exists())

    def test_missing_or_invalid_consumer_stops_without_replacement(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            shutil.rmtree(project / "app")
            (project / "src").mkdir()
            for settings in ('source = "src"\nmodule = "json.tool"', "", "source = '..'", "source = 'framework'", "source = '.'",
                             "source = 'src'", "module = 'sys'", "args = 'shell'"):
                if settings:
                    (project / "ckeletin-project.toml").write_text("[compatibility]\n" + settings)
                result = perform(project, upstream)
                self.assertTrue(result.stopped, settings)
                self.assertIn("compatibility", result.message)
                self.assertEqual((project / "framework/marker.py").read_text(), "base\n")
                self.assertFalse((project / ".ckeletin-imported").exists())

    def test_default_and_explicit_ref_are_distinct(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            subprocess.run(["git", "-C", str(upstream), "switch", "-c", "stable"], check=True, capture_output=True)
            (upstream / "framework" / "VERSION").write_text("0.3.0\n", encoding="utf-8")
            commit_all(upstream, "advance stable")
            self.assertEqual(perform(project, upstream, dry_run=True, ref="main").after, "0.2.0")
            self.assertEqual(perform(project, upstream).after, "0.3.0")

    def test_replace_reports_versions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            keep = (project / "app" / "keep.py").read_bytes()
            result = perform(project, upstream)
            self.assertTrue(result.kept, result.message)
            self.assertEqual(result.before, "0.1.0")
            self.assertEqual(result.after, "0.2.0")
            self.assertEqual((project / "framework" / "marker.py").read_text(encoding="utf-8"), "new\n")
            self.assertEqual((project / "app" / "keep.py").read_bytes(), keep)

    def test_dry_run_shows_a_difference(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            (project / "framework" / "marker.py").write_text("local\n", encoding="utf-8")
            commit_all(project, "local")
            before = (project / "framework" / "marker.py").read_bytes()
            result = perform(project, upstream, dry_run=True)
            self.assertFalse(result.stopped, result.message)
            self.assertFalse(result.kept)
            self.assertIn("dry run", result.message)
            self.assertIn("local difference", result.message)
            self.assertIn("marker.py", result.difference)
            self.assertEqual(result.after, "0.2.0")
            self.assertEqual((project / "framework" / "marker.py").read_bytes(), before)

    def test_committed_difference_stops(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            (project / "framework" / "marker.py").write_text("local\n", encoding="utf-8")
            commit_all(project, "local")
            result = perform(project, upstream)
            self.assertTrue(result.stopped)
            self.assertFalse(result.kept)
            self.assertIn("stopped", result.message)
            self.assertEqual((project / "framework" / "marker.py").read_text(encoding="utf-8"), "local\n")

    def test_discard_says_so(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            (project / "framework" / "marker.py").write_text("local\n", encoding="utf-8")
            commit_all(project, "local")
            result = perform(project, upstream, discard=True)
            self.assertTrue(result.kept, result.message)
            self.assertTrue(result.discarded)
            self.assertIn("discarded", result.message)
            self.assertEqual((project / "framework" / "marker.py").read_text(encoding="utf-8"), "new\n")

    def test_dirty_tree_is_not_discarded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            (project / "framework" / "marker.py").write_text("dirty\n", encoding="utf-8")
            result = perform(project, upstream, discard=True)
            self.assertTrue(result.stopped)
            self.assertIn("uncommitted", result.message)
            self.assertEqual((project / "framework" / "marker.py").read_text(encoding="utf-8"), "dirty\n")

    def test_compatibility_restores_a_difference(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            (project / "framework" / "marker.py").write_text("local\n", encoding="utf-8")
            commit_all(project, "local")
            result = perform(project, upstream, compatibility=True)
            self.assertFalse(result.kept, result.message)
            self.assertFalse(result.stopped)
            self.assertIn("project unchanged", result.message)
            self.assertIn("local difference preserved", result.message)
            self.assertEqual((project / "framework" / "marker.py").read_text(encoding="utf-8"), "local\n")

    def test_missing_recorded_ref_stops(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            subprocess.run(["git", "-C", str(upstream), "tag", "-d", "v0.1.0"], check=True, capture_output=True)
            result = perform(project, upstream)
            self.assertTrue(result.stopped)
            self.assertFalse(result.kept)
            self.assertEqual((project / "framework" / "marker.py").read_text(encoding="utf-8"), "base\n")

    def test_unreadable_git_status_stops(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            shutil.rmtree(project / ".git")
            result = perform(project, upstream)
            self.assertIn("cannot read git status", result.message)
            self.assertTrue(result.stopped)

    def test_result_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project, upstream = base_pair(Path(tmp))
            body = perform(project, upstream).as_dict()
        for key in ("before", "after", "kept", "stopped", "discarded", "difference", "message"):
            self.assertIn(key, body)
        self.assertTrue(body["kept"])
        self.assertFalse(body["stopped"])
        self.assertIsNone(body["difference"])

    def test_rewritten_names_are_not_a_difference(self) -> None:
        self.assertEqual(REWRITTEN_NAMES, frozenset())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            local = root / "local"
            upstream = root / "upstream"
            local.mkdir()
            upstream.mkdir()
            (local / "keep.py").write_text("same", encoding="utf-8")
            (upstream / "keep.py").write_text("same", encoding="utf-8")
            (local / "skip.py").write_text("old", encoding="utf-8")
            (upstream / "skip.py").write_text("new", encoding="utf-8")
            self.assertEqual(tree_diff(local, upstream, ignore=frozenset({"skip.py"})), "")
            self.assertEqual(tree_diff(local, upstream), "skip.py")

    def test_replace_rejects_a_nested_tree(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            (project / "framework").mkdir(parents=True)
            (project / "app").mkdir()
            code = replace_framework(project, project / "framework")
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
