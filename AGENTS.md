# ckeletin-py

## Purpose

This repository is the Python implementation of the ckeletin spec. It is the frame a bespoke Python CLI should start from. The spec stays language-neutral. This tree records how Python meets each requirement, including the enforcement rung.

## Directory

- `app/__main__.py` is the entry. It only calls the command layer.
- `app/commands/` is the command layer. argparse is imported only there.
- `app/logic/` is the business logic. It returns data and does not print. Each top-level module or subpackage is one feature. Keep imports within that feature, the standard library and allowed framework services. Put shared logic in the infrastructure layer.
- `app/public/` is the public surface.
- `framework/` is infrastructure. An update replaces this tree and leaves `app/` byte for byte.
- `tests/` holds the checks.

## Commands

Use Python 3.11 or newer. CI checks 3.11 and 3.14 and tests the refusal on 3.10.

### First test run

From the repository root in a POSIX shell, create a virtual environment,
check the interpreter before installing dependencies and run the suite.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -B -S -m framework
python -m pip install -r requirements.txt
python -m pytest
```

Stop if the version check fails. Select a supported interpreter and create
the environment with it. If Python reports `No module named pytest`, activate
the environment and repeat the install and test commands with that same
Python. Look for the full suite summary, including the update tests. Running
only `tests/test_docs.py` can miss a regression elsewhere.

- Build with `python -m compileall -q app framework`.
- Test with `python -m pytest`.
- Check with `python -m app check`.
- `python -m app` runs the default command.
- `python -m app version` prints version, commit, date, and dirty.
- `python -m app catalog` prints the command surface.
- `python -m app conform` checks the conformance report against the mapping.
- `python -m app release` runs the release gate.
- Update only in a generated project. Follow its README and commit `framework/` and `.ckeletin-imported` together.

## Conventions

- Write the failing test first. The test and the implementation land together.
- Declare application keys and their defaults in `[project_options]` in `ckeletin-project.toml`. Read them with `settings.value("app.region")` in commands. Keep framework keys in `framework/config.py` and override their defaults in `[defaults]`.
- Business logic returns values. `framework/output.py` writes stdout, stderr, and the audit log.
- `--output text` and `--output json` select the user-facing stream. The flag beats the environment, which beats the project config file, which beats the project default, which beats the framework default.
- Do not import a mock generator in tests.
- A provider note belongs in CLAUDE.md, which points here.

## Troubleshooting

- `lint-imports` must run with its working directory at the package root.
- An unknown config key fails at load.
- `CKELETIN_NO_UPDATE_NOTICE=1` turns the update notice off. The notice does not run when `CI=true`.
- Coverage is statement coverage of `app` and `framework` with a floor of 85 percent. `.coveragerc` has no exclusions.
- `python -m app conform` on a derived project says it verified nothing. It does not fail the release.
