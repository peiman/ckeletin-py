# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
- The README opens with the banner. It no longer says the checkout is local. The spec pin stays 0.13.1, and the page says this tree has not been checked against 0.14.0. The "built with" credit sits after the layout.
- A "built with ckeletin-py" credit. The image is `logo/built-with-ckeletin-py.svg`. A new project keeps that credit and the link still points at ckeletin-py. The project list is `SHOWCASE.md`, and init does not copy it.
- Python implementation of ckeletin spec 0.13.1, built on the four-check probe.

[Unreleased]: https://github.com/peiman/ckeletin-py/compare/v0.1.0...HEAD
