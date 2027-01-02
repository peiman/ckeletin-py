# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- New projects accept `--output` and `--config` on either side of the command. The last explicit value wins. JSON catalogs distinguish help in `parser_exits` and list root-only options in `root_flags` when present. Strict readers must allow these fields and output choices. Framework updates leave existing applications and tests unchanged.

- Set `env_prefix = "CEDAR_"` above the first table in `ckeletin-project.toml` to isolate application settings. The default remains `CKELETIN_`. Update previews check that candidates honor the selected prefix.

- Applications can declare their own settings in `[project_options]` in `ckeletin-project.toml`. The keys and defaults survive framework updates.

- New projects can declare ordered positional arguments on a command. The parser and JSON catalog share the names, required arguments and choices.

- The external package checker can check declared source locations with `--layout`. Its JSON identifies the package and import boundary, and reports missing and unexpected locations separately.

- Run `python -B -S -m framework` before installation to check for Python 3.11 or newer. The CLI, scaffold, updater and package checker explain the minimum on Python 3.10.

- Version comparisons identify the upstream revision. Update results identify the selected commit even when the framework version stays the same.

- Existing projects using the update API can select a six-file runtime and run development checks from a separate checkout. The updater compares the recorded installation before switching in either direction.

- Update previews and replacements can run additional consumer gates. A nested project can include selected repository inputs and run a check from the copied Git root.

- Check one public-to-private dependency in an existing named package with `python -m framework.checks.package`. It lists the modules it inspected and reports the import chain.

- Update previews can include selected project files and directories from the working copy with `compatibility.inputs`.

- Projects with a named package can choose a source directory and a module to run during framework update previews.

### Fixed

- `python -m app check` now flags direct calls in `framework/` that import an application layer using a literal absolute name with `importlib.import_module` or `__import__`. Review computed names and ambiguous bindings separately.

- A generated CLI now uses the loaded application's name, version and defaults when launched elsewhere. Existing projects should port the dispatcher change described in the README after updating the framework.

- Generated guides now show how to preview and install one exact framework revision and commit its import record so the next update can run.

- New projects include the Python environment, dependency installation and first test commands in both generated guides.

- On POSIX, preview and update preserve ordinary file permissions on declared inputs. A project gate can now run an executable helper without losing its veto or treating a required helper as missing.

- Framework updates refuse the reference implementation and reject combining `--dry-run` with `--check` so a requested compatibility check cannot be silently skipped.
- The guide check catches direct provider instructions beside a file reference and accepts neutral text such as `nextCursor`. Other wording still needs review.

- `check` reports a missing, blank or unreadable `AGENTS.md` and accepts different heading names. Guide accuracy and usefulness still need review.

- Both conformance and release reject a skipped check when the reference is required. Unknown project identities fail. The scaffold's JSON commands now report the subject and outcome separately from command success.

- Provider guide checks now catch links that still say `AGENTS.md` but point at another file, even when a working import is present.

- A missing consumer stops the update cleanly. The preview ignores inherited `PYTHONPATH` and checks where the selected entry point loads from.

- The source release workflow requires a current spec, a matching version tag and a successful reference check. A derived project's no-op cannot authorize publication.

- Conformance reports flag missing checks and missing violation tests for enforcement claims. They prompt review of whether stronger enforcement is feasible and treat structural and compile-time enforcement as equally strong.

- Keep nested repositories, linked worktrees and independent Python projects out of layer checks, test discovery and coverage. Tool-only configuration still belongs to the project.

- Ignore build metadata when comparing framework versions. Skip the update notice when CI uses a numeric flag such as `CI=1`.

- Read the current upstream default branch for update checks. JSON errors now include a nullable `details` field. A stopped update reports its versions and whether it kept or discarded changes.

- Use the upstream repository’s HEAD when no ref is supplied. An explicit `--ref main` still selects `main`.

- The renderer now honors a supplied log opener even when its truth value is false.

- The test import check catches aliases such as `from unittest import mock as fake` and imports of mock submodules. Relative imports of local modules remain valid.

- The optional layer tests now use a separate example project so custom commands can import your business logic without breaking `check`.

- The layer check accepts projects without `app.logic` or `app.public`. It applies the remaining import rules in a temporary copy and preserves your `.importlinter`.

- The layer check now inspects the body of `entry()` and the exit guard in `app/__main__.py`. Keep custom startup work in the command layer.

- Reject misplaced Python modules and prevent public packages from importing commands or the entry point. Existing consumers can add `app.commands` and `app.__main__` to the public contract in their own `.importlinter`.

- The layer check now catches static imports between features under `app.logic` and direct third-party dependencies. Group a feature’s own modules in a subpackage.

- Running `check` keeps test output out of the audit file selected through the project's environment variable. The command still records its own result there.

- Configuration errors respect the requested output mode and audit destination from the environment. An explicit output flag still takes precedence.

- Audit records preserve the error code and message. A short write or failed flush no longer counts as delivered output.

- Version output ignores untracked files when reporting whether tracked source has changed.
- A project covering 849 of 1,000 statements now fails the 85% floor even when the displayed percentage rounds up. Changelog checks validate calendar dates, ordering, section placement and comparison links.
- The spec 0.16.0 report lists declarations and the spec digest. It makes no claim that a person has reviewed the release text. Reviewers can approve it unchanged.
- Projects initialized from v0.1.0 own their tests. Update any assertions tied to the old report format in tests/test_conform.py to check the declaration count and the vendored spec instead of a static pass flag.

### Changed

- CLI audit logs default to per-user, per-application state. Existing logs stay where they are. To choose a file, set `CKELETIN_APP_LOG_FILE` with the default prefix or `CEDAR_APP_LOG_FILE` with `env_prefix = "CEDAR_"`. A late write or close failure preserves the delivered result and reports the audit failure on stderr with a nonzero exit.

- The conformance report targets spec 0.20.0. CL-001 separates the root changelog check from the review of which history maintainers treat as authoritative.

- The catalog omits the optional `exclusive_groups` and `value_count` fields. Callers cannot infer flag relationships or total positional counts from their absence.

- Adopt spec 0.17.0. Help and usage errors exit before logging starts. The version command still writes an audit record.

- Consumer acceptance now tests upgrades from v0.1.0. It verifies that a framework edit committed locally stays protected even if it matches unreleased upstream work, and that restoring the original framework allows the upgrade to proceed.

## [0.1.0] - 2026-12-13

### Changed

- The upstream consumer check now runs fresh applications on Windows and macOS and the full Linux lifecycle, including a rehearsal of the first release.

### Fixed

- Reapplying a clean imported revision leaves both the framework directory and the import record in place.

- A failed output flush leaves no success record in the audit log.

- Updates preserve consumer files, use a recorded import revision and check compatibility in a temporary project. Stopped updates and invalid configuration return errors in JSON mode.
- Derived projects use their own name and keep reference evidence out of their first check. Release checks reject unmet requirements.

### Added

- The upstream PR check runs fresh and previous consumers against the exact candidate. Conformance now targets spec 0.15.0.

- CI checks the reference release verdict at the existing spec pin and runs the first project check on a new Python scaffold.

- Run `python -m framework.scaffold ../demo` from the checkout to create a named project in an empty directory.

- The README opens like the Go and Rust pages: the banner, a short account of the tree, then the credit, then how to run it.
- The banner skull no longer has a hole where the green field showed through, and PY uses the same pixel letters as CKELETIN.
- The test runner is pytest. `unittest.mock` and `pytest_mock` stay forbidden.
- The banner and the large mark use the snake-through-the-ribs skeleton on a transparent field. The wordmark is green and sits on the right.
- A "built with ckeletin-py" credit. The image is `logo/built-with-ckeletin-py.svg`. A new project keeps that credit and the link still points at ckeletin-py. The project list is `SHOWCASE.md`, and init does not copy it.
- The first Python source release includes the CLI, the updatable framework and the conformance report for spec 0.15.0.

[Unreleased]: https://github.com/peiman/ckeletin-py/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/peiman/ckeletin-py/releases/tag/v0.1.0
