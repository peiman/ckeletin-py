<div align="center">

![ckeletin-py](logo/ckeletin-py-banner.png)

**The Python frame for a bespoke CLI. The same spec Go and Rust meet, checked with Python tools.**

[![License](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Spec](https://img.shields.io/badge/spec-0.20.0-blueviolet)](https://github.com/peiman/ckeletin)

</div>

The spec pin is 0.20.0. The [consumer suite](https://github.com/peiman/ckeletin/tree/main/acceptance) checks each PR against a previous source revision and a fresh application. The [v0.1.0 source release](https://github.com/peiman/ckeletin-py/releases/tag/v0.1.0) includes the CLI and the framework. The large mark is [logo/ckeletin-py-logo-large.png](logo/ckeletin-py-logo-large.png).

---

## TL;DR

ckeletin-py is the Python implementation of the ckeletin spec. It is the frame a bespoke Python CLI starts from. Each requirement's enforcement rung is recorded in `ENFORCEMENT.md` and `conformance-report.json`. A lower rung is a recorded fact. It is not a smaller requirement.

- **The framework updates on its own** — updates replace `framework/` and refresh `.ckeletin-imported` while keeping `app/` byte for byte
- **The layers stay apart** — argparse is imported only in `app/commands/`. `app/logic/` returns data and does not print
- **The check is one command** — `python -m app check` runs local quality checks. Statement coverage of `app` and `framework` has a floor of 85 percent
- **Tests use pytest** — `unittest.mock` and `pytest_mock` are rejected

## What You Get

ckeletin-py is both a **scaffold** (start a project from this tree) and a **framework** (`framework/` is replaced by an update):

```
my-app/
├── framework/              # FRAMEWORK — an update replaces this tree
│   ├── config.py           # config keys
│   ├── output.py           # stdout, stderr, and the audit log
│   ├── conform.py          # conformance check
│   └── scaffold.py         # writes a derived project
│
├── app/
│   ├── __main__.py         # entry — calls the command layer
│   ├── commands/           # YOUR commands — argparse lives only here
│   ├── logic/              # YOUR business logic
│   └── public/             # YOUR public surface
├── tests/                  # YOUR checks
├── ckeletin-project.toml   # YOUR defaults
└── VERSION                 # the version an update compares
```

**The scaffold** starts a project from this tree. It writes a fresh README, `AGENTS.md`, and changelog, and it does not copy `SHOWCASE.md` or `RESULTS.md`.

**The framework** keeps working: config keys, output, the conformance check, and the updater.

## Built with ckeletin-py? Show it

[![Built with ckeletin-py](https://raw.githubusercontent.com/peiman/ckeletin-py/main/logo/built-with-ckeletin-py.svg)](https://github.com/peiman/ckeletin-py)

This credit can be removed.

The image means this project is built on ckeletin-py. It does not mean ckeletin-py endorsed or reviewed the project. Use the image unchanged and link it to the repository above. The badge is a credit, not the licence notice.

Markdown:

```markdown
[![Built with ckeletin-py](https://raw.githubusercontent.com/peiman/ckeletin-py/main/logo/built-with-ckeletin-py.svg)](https://github.com/peiman/ckeletin-py)
```

HTML:

```html
<a href="https://github.com/peiman/ckeletin-py">
  <img src="https://raw.githubusercontent.com/peiman/ckeletin-py/main/logo/built-with-ckeletin-py.svg" alt="Built with ckeletin-py" height="20">
</a>
```

Plain text, for a file nobody renders:

```text
Built with ckeletin-py · https://github.com/peiman/ckeletin-py
```

Projects that use it are listed in [SHOWCASE.md](SHOWCASE.md).

---

## Run

The current source requires **Python 3.11 or newer**. We test 3.11 and
3.14 in CI. The runtime uses the standard library's `tomllib`, and the
pinned development tools also require at least 3.11.

Run these commands in a Git checkout. The first command checks the
interpreter without installing anything. Scaffolding records the checkout's
commit for updates. For the [v0.1.0 tag](https://github.com/peiman/ckeletin-py/tree/v0.1.0),
use Python 3.14 and skip the first command. That release predates the check.

```sh
python3 -B -S -m framework
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest
.venv/bin/python -m app check
```

`python -m app` prints the configured message.

## Start a project

From a clean source checkout with the environment above, choose an empty directory outside the checkout.

```sh
.venv/bin/python -m framework.scaffold ../demo
cd ../demo
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m app check
.venv/bin/python -m app --output json catalog
```

Read `data.commands` for operations and `data.global_flags` for options you
can use before or after a command. For example, `python -m app hello --output json`
returns the same response as `python -m app --output json hello`. Repeating
`--output` or `--config` uses the last explicit value. Pass any `root_flags`
before the command.

Each `parser_exits` row identifies a path, with `[]` for the root. The listed
`-h` and `--help` controls print help and exit before dispatch, even in JSON
mode. Use the `version` command for a normal result. This CLI has no
`--version` switch. Strict readers should allow the optional `parser_exits`
and `root_flags` fields and `possible_values` on options. Existing projects
retain their command code and tests across framework updates.

For commands that take positional values, declare them in order on
`Command` in `app/commands/surface.py`. For example,
`positionals=(Positional("id"), Positional("style", required=False, choices=("long", "short")))`
accepts an ID followed by an optional style. The parser and JSON catalog
read the same declaration. An absent `positional_args` field leaves the
argument shape unspecified.

The catalog names the project `demo`. Initialize version control in the project and commit the files, including `.ckeletin-imported`. It records the source revision for the first update.

### Add an application setting

Declare the key and its default together in `ckeletin-project.toml`. Leave
`framework/config.py` unchanged so the next update can replace it safely.

```toml
[project_options]
app.region = "north"
```

Read `settings.value("app.region")` in a command and pass the result to
business logic. To try it from the project root, run
`python -c 'from pathlib import Path; from framework.config import load; print(load(Path.cwd()).value("app.region"))'`.
It prints `north`. An `[options]` entry in a file passed with `--config`
overrides the default. The environment variable `CKELETIN_APP_REGION`
takes precedence over both.

Use lowercase letters, digits and underscores with at most one dot. Start
each part with a letter. Values are TOML scalars read as strings. Each key
must have its own environment variable. Keep `[defaults]` for overriding
existing framework keys such as `app.message`. Unknown overrides fail.

For an older project, update the framework before using this table. If
you already added keys to `framework/config.py`, save your changes, move
the declarations to the project file and migrate imports to
`settings.value(...)` in a working copy. Restore the original framework
from the recorded revision and commit the migration before updating.
The updated preview checks that the candidate can read every declared
project option, even when the catalog command never uses it.

### Run two projects side by side

The generated CLI reads its name, version and defaults from the source
tree that supplied `app`. Paths passed to `--config` and explicit relative
log paths still start in the caller's directory. To run a particular
source tree from elsewhere, use its interpreter and select its imports
explicitly. For example, on macOS or Linux, with `project` set to the
absolute path of the project, run

```sh
PYTHONPATH="$project" "$project/.venv/bin/python" -P -m app --output json catalog
```

By default, every project accepts `CKELETIN_APP_MESSAGE`. To isolate
one project's settings, add `env_prefix = "CEDAR_"` above the first table
in `ckeletin-project.toml`. Use uppercase letters, digits and single
underscores, starting with a letter and ending with an underscore.
The project now reads `CEDAR_APP_MESSAGE`, `CEDAR_APP_REGION` and
`CEDAR_APP_LOG_FILE` without falling back to shared settings. Choose a
distinct prefix for each app. Framework controls such as
`CKELETIN_NO_UPDATE_NOTICE` keep their names.

For an existing project, update the framework first. The updater leaves
`app/` and tests alone. In `app/commands/dispatch.py`, use
`Path(__file__).resolve().parents[2]` as the root for `read_identity`,
`load` and `error_settings`. Keep `--config` relative to the caller.
Port the matching CLI tests with this change. Tests that simulate a
different project should pass its root explicitly. Update any scripts
that supply settings before opting into a prefix.

### Find the audit log

For a project named `demo`, look in `$XDG_STATE_HOME/demo/logs/app.log`
(default `~/.local/state/demo/logs/app.log`) or
`%LOCALAPPDATA%/demo/logs/app.log` on Windows. The name comes from the
project beside the framework. Two installations with the same name share
that location. On POSIX, new files use mode `0600` and new log directories
use `0700`. Windows uses the user profile's inherited permissions.

To choose a different file, use your project's environment prefix.
Set `CKELETIN_APP_LOG_FILE` with the default prefix. With
`env_prefix = "CEDAR_"`, set `CEDAR_APP_LOG_FILE` instead.
If the variable is unset, the CLI checks `app.log_file` in the
`[options]` table of `--config`, then in the project's `[defaults]`.

Explicit relative paths still resolve from the working directory.
Existing files at explicit paths keep their permissions. Updating the
framework leaves old logs in place. Review who can read them.

The new updater and test runner isolate their default audit locations.
During the first upgrade an older updater may still record its catalog
probe in the new log. Explicit log overrides also apply to preview commands.

Parser help and usage errors leave the log untouched. If opening it fails,
the command returns an error. If the audit write or close fails after
output, stdout retains the original result, stderr warns and the process
exits nonzero. Check whether a change took effect before retrying it.

### Update the framework

Start with a clean Git working tree. For a new project, initialize Git and
commit the generated files, including `.ckeletin-imported`. Replace `PATH`
with a local ckeletin-py checkout containing both the recorded revision
and the target. Use the target's full commit ID for `REVISION`. Two commits
can have the same version.

Inspect the changes, check compatibility in a temporary copy, then apply
the same revision. Stop if a step fails.

```sh
python -m app update --upstream PATH --ref REVISION --dry-run
python -m app update --upstream PATH --ref REVISION --check
python -m app update --upstream PATH --ref REVISION
```

Run `python -m app check` and review the diff. The updater leaves `app/`
alone. If the checks pass, commit `framework/` and `.ckeletin-imported` together.
An uncommitted import record blocks the next preview.

The default preview compiles `app/` with the candidate framework and runs
`python -m app --output json catalog` when the entry exists. An existing
consumer using `framework.update.perform` can choose a different read-only
smoke test in `ckeletin-project.toml`. For example, with `src/toolbox/cli.py`:

```toml
[compatibility]
source = "src"
module = "toolbox.cli"
args = ["list"]
inputs = ["docs", "README.md"]
```

Choose one top-level directory named with a Python identifier. Keep it
free of symlinks. The updater copies that directory into a disposable
project with the candidate framework and runs the module there. Arguments
are literal strings. A missing source, wrong entry location or nonzero exit
stops replacement. Python ignores inherited `PYTHONPATH` in the preview.
Installed dependencies remain available.

Use optional `inputs` when the command reads files outside the source
directory. List only the top-level files and directories it needs. In
this example the preview copies the current `docs/` tree and `README.md`,
including uncommitted edits. Missing inputs, links, nested Git repositories,
hidden top-level names and paths with separators stop the update. Omit
`inputs` for a source-only check. The project configuration and `VERSION`
are copied automatically when present.

To require more checks, add ordered `[[compatibility.gates]]` tables. For
example, suppose the Git root contains `rules.yaml`, `library/` and your
project `tool/`. In `tool/ckeletin-project.toml`:

```toml
[compatibility]
source = "src"
module = "toolbox.cli"
args = ["catalog", "--check"]
inputs = ["docs"]
repository_inputs = ["rules.yaml", "library"]

[[compatibility.gates]]
module = "toolbox.cli"
args = ["layers", "rules.yaml"]
cwd = "repository"
```

The catalog runs in the temporary `tool/` directory. The second command
runs one level up. It sees the copied rules and library beside `tool/`,
including the candidate at `tool/framework/`. List every project input
the check must inspect. Only declared siblings are copied. The same
name and link restrictions apply to both input lists. Repository gates
require a project directly below the Git root. For a project at the root,
use `inputs` and leave `cwd` at its default, `"project"`.

Each gate names a module in the same source tree. Gates run in separate
Python processes sharing the temporary files. Both preview and replacement
stop on the first failure. A dry run skips execution. Use read-only gates.
Only the original extracted candidate is installed on success.

A successful preview covers only the chosen invocation. Choose a command
that actually uses the framework services you depend on. Run trusted code
only. A temporary copy does not isolate a command from the rest of the
machine. Scaffolding and the reference layer checks still target `app/`.

When a newer framework version is available, `python -m app check` prints
the version and update command on stderr in text mode. Build metadata
does not affect the comparison. The check skips the notice when `CI` or
`GITHUB_ACTIONS` is `true` or `1`. Set `CKELETIN_NO_UPDATE_NOTICE=1` to opt out.

In JSON mode, `check` reports the comparison with the default branch of
`origin` in `data.framework_update`. A failed check puts the notice in
`error.details.framework_update`. A successful `update` reports `before`,
`after`, `kept`, `stopped` and `discarded` in `data`. On an update refusal
read those fields from `error.details`. The top-level `data` stays null on
failure. Errors without additional details use `details: null`.

In `data.framework_update`, `update_available` compares versions.
`upstream_revision` identifies the Git commit used to read the upstream
version. Two commits can carry the same version. A reason of `current`
means there is no newer version. A comparison without a Git revision
reports `upstream_revision` as null. Both commands also show
`recorded_revision` when they read a full commit ID from the previous
import record. Local edits can still exist at that revision.

The update command resolves
its target separately. Check `target_revision` for the selected commit
and `kept` to see whether the replacement stayed in the project.
A dry run shows the target and leaves `kept` false. A refusal before
target selection reports a null target.

If replacement is interrupted, confirm the updater has stopped. Save the worktree and index, including any `.ckeletin-update-*` directory. When the old import record is still present, move the partial `framework/` aside and move the matching `previous/` backup back to `framework/`. If the record changed too, restore both paths from the last reviewed commit after preserving any edits. Keep unrelated staged files and drafts. Run `python -m app check` and a familiar command before retrying.

## Keep development tools outside an existing application

A project that uses only configuration, output, build information and
project identity can install those services without the development
checks. The generated CLI needs the full framework for its own commands.
Keep its default installation.

The runtime services also require Python 3.11 or newer. Run the interpreter
check from a full checkout using the application's Python. Running the
package checker or an update preview under a separate Python 3.11 environment
does not establish that the application runs under Python 3.10.

Start with an existing managed import. In the project's
`ckeletin-project.toml`, add `installation = "runtime"` inside
`[compatibility]`, **before** any `[[compatibility.gates]]`. Choose a
command that actually uses the services and include your repository
checks. Run the updater from a separate, trusted ckeletin-py checkout
with the recorded revision available. For example, from that checkout, set `REV` to the reviewed commit ID:

```sh
.venv/bin/python - /path/to/tool "${REV:?set REV to a commit ID}" <<'PY'
from pathlib import Path
import sys
from framework.update import perform

result = perform(Path(sys.argv[1]), Path.cwd(), ref=sys.argv[2], compatibility=True)
print(result.message)
raise SystemExit(int(result.stopped))
PY
```

Use the same commit for the preview and replacement. Change
`compatibility=True` to `compatibility=False` to apply. The updater
reruns the selected gates before replacing files. Commit `framework/` and
`.ckeletin-imported` together.

The runtime contains `VERSION`, `__init__.py`, `buildinfo.py`, `config.py`,
`output.py` and `project.py`. These files use the standard library. The
updater and checks stay in the tool checkout. The record
`runtime-v1:<commit>` identifies the exact file set and revision. A
plain commit still identifies the full tree. Each update checks the
installed set for local changes before preparing the requested one.
To switch back, set `installation = "full"` explicitly. Removing the
setting while a runtime is installed stops the update.

## Check a boundary in an existing package

Suppose a repository contains `tools/pyproject.toml` and an installed
package in `tools/src/toolbox/`. You want to know whether its public
`api` module depends on a private `engine` module. From the parent
repository, with this framework and its check dependencies available, run

```sh
python -m framework.checks.package tools/src/toolbox toolbox.api toolbox.engine
```

If the application has a runtime-only framework, run the checker from
the same parent directory using the **tool checkout** and its environment.
In a POSIX shell, `-P` keeps the local framework off the front of the
module search path.

```sh
tools=/absolute/path/to/ckeletin-py
PYTHONPATH="$tools" "$tools/.venv/bin/python" -P -m framework.checks.package \
  tools/src/toolbox toolbox.api toolbox.engine
```

The first argument selects a regular package directory with `__init__.py`.
The other two arguments name disjoint modules or subpackages in it. The
checker inventories owned `.py` files and checks a temporary copy with
Grimp, the graph library used by Import Linter. It does not import the
selected package. A nested Python project, virtual environment or Git
checkout inside the package stays outside the graph. Explicit selection
can cross a Python project manifest. It cannot cross a Git checkout or
follow a directory link.

### Check placement inside the package

Suppose `toolbox/` contains the subpackages `api/` and `engine/` and a
shared module `bridge.py`. From the parent repository, use the same
external checker to enforce those three locations as well as the import rule.

```sh
PYTHONPATH="$tools" "$tools/.venv/bin/python" -P -m framework.checks.package \
  tools/src/toolbox toolbox.api toolbox.engine --layout api engine bridge.py
```

List every direct child that should contain owned Python source. Use a
directory name without a slash or an exact filename with its `.py` suffix.
The selected package's `__init__.py` is required automatically. A directory
counts only when the inventory includes source under it. A directory name
allows descendants. It says nothing about their internal arrangement.

| Exit | What the checker found |
| --- | --- |
| 0 | No forbidden path. Every requested location matched. |
| 1 | A forbidden path, an unexpected source location, or both. |
| 2 | Invalid input or incomplete evidence, such as a missing endpoint or declared source. |

The JSON identifies the directory, endpoints, modules and `forbidden_chain`.
Without `--layout`, `layout` is null and placement is unchecked. With it,
compare `required`, `missing` and `unexpected`. For example, `api_extra/`
with its own Python source is unexpected even when `api/` is allowed.
A missing location takes precedence over a violation in the exit code.
When the graph can be built, both findings remain visible.

Choose the locations from the design you want to enforce. Generating them
from the files present on each run would accept any new directory.
In a disposable copy, add a misplaced file, then separately add an import
from `api` through `bridge` to `engine`. Check the reported location and
path, remove the changes and require a clean result.

This checks one package and one static dependency rule. Other packages,
dynamic imports and the rest of the repository remain outside the result.
A successful check gives no project-wide conformance credit. The generated
CLI still enforces the layout below with `python -m app check`.

## Layout

- `app/__main__.py` is the entry.
- `app/commands/` is the only layer that imports argparse.
- `app/logic/` is business logic.
- `app/public/` is the public surface.
- `framework/` is replaced by `python -m app update --upstream PATH`.

The 2026-11-09 four-check probe is recorded in [RESULTS.md](RESULTS.md). `lint-imports` still has to be run with its working directory at the package root.

## Reading the conformance result

`python -m app conform` and `python -m app release` check the local
declarations for the named implementation. The release workflow separately
checks the current spec. A project with `role = "derived"` and a name
can run either command without blocking its own release. It announces
that it verified nothing.

When a script needs the reference check to run, use
`CKELETIN_REQUIRE_REFERENCE=1 python -m app --output json conform`.
The same setting works with `release`. A skipped check then exits nonzero.

| Outcome | Meaning | Ordinary exit | Required reference exit |
| --- | --- | --- | --- |
| `checked` | Reference declaration checks passed | 0 | 0 |
| `skipped` | Named derived project, no verification | 0 | 1 |
| `failed` | Unknown identity or a failed check | 1 | 1 |

Read `subject` and `outcome` from `data` on success or `error.details`
on gate refusal. An unknown subject is null. A configuration or output
error can occur outside the gate. Treat missing evidence as inconclusive.
A checked declaration does not prove execution of every requirement.

A framework update preserves existing command handlers. The stricter
exit behavior reaches callers of `run_conform` and `release_gate`.
Older projects can adopt the new JSON fields by updating their own
handlers to use `framework.conform.evaluate`.

## Source releases

The [source release workflow](.github/workflows/release.yml) checks the
reference against the latest spec weekly. A dispatch on a branch also
checks without publishing. To publish after changelog review, dispatch
the workflow on the existing `vX.Y.Z` tag matching `VERSION`. Publication
requires passing project checks, a matching spec manifest and a successful
`python -m app release` for the reference implementation. The local
command alone uses the pinned manifest and never publishes.
