# Enforcement audit

These are declarations. Verification requires a run or review for the relevant source.

Generated from `framework/mapping.py` and `framework/spec-requirements.json`.

## Python decisions

Coverage describes the limits of each static check. These local rules add no spec requirements.

| Decision | Mechanism | Coverage | Gap |
| --- | --- | --- | --- |
| Keep framework keys in one registry. Pass named keys to `get()` in `app/`. | `framework/checks/config_keys.py::find_raw_config_gets` | partial | The script flags simple `KEY_*` assignments and literal first arguments to bare `get()` calls. It misses aliases and concatenated keys. |
| Keep `run*` functions in `app/commands/` within 35 lines. | `framework/checks/thin_commands.py::find_fat_commands` | partial | Length alone cannot tell whether a command contains business logic. Helpers with other names escape the limit. |

## Spec declarations

Status records the declaration. Enforcement names the rung used for that requirement.

| Requirement | Status | Enforcement | Gap |
| --- | --- | --- | --- |
| CKSPEC-AGENT-001 | declared | script | Accuracy and completeness of the guide need review. |
| CKSPEC-AGENT-002 | declared | script | Review indirect wording, examples, other languages and providers outside the check. |
| CKSPEC-AGENT-003 | declared | script | Other citation formats, provider guidance and duplicated content need review. |
| CKSPEC-AGENT-004 | declared | honor-system | Matching English labels cannot establish whether a contributor can follow the instructions. |
| CKSPEC-AGENT-005 | declared | script | The absence of a second interface is an analysis of the tree. A new transport would be a new module, which this check does not forbid by name. |
| CKSPEC-AGENT-006 | declared | test | Aliases and flag combinations need separate evidence. The catalog omits optional exclusive_groups and value_count. Flag relationships and total positional counts remain unknown to callers. |
| CKSPEC-AGENT-007 | declared | script | Ownership is by path. A file added outside the classified set is dropped on init, which is safe and may surprise a new artifact until it is classified. |
| CKSPEC-ARCH-001 | declared | script | The reference uses all four layers. The import check supports consumers without app.logic or app.public. Paths alone do not prove responsibilities. |
| CKSPEC-ARCH-002 | declared | linter | Import Linter is a linter. Python has no compile-time visibility between these packages. |
| CKSPEC-ARCH-003 | declared | linter | The entry imports the command layer, and that layer imports argparse. A forbidden-import contract on the entry would treat that intended chain as a violation, so the entry is checked as source text. |
| CKSPEC-ARCH-004 | declared | script | The script resolves static imports, including relative names. Dynamic imports still need review. |
| CKSPEC-ARCH-005 | declared | linter | The guarantee is the linter, not the compiler. |
| CKSPEC-ARCH-006 | declared | script | The command implementation still needs review. |
| CKSPEC-ARCH-007 | declared | linter | .importlinter forbids app.public imports of the entry point, commands and logic. |
| CKSPEC-CL-001 | declared | script | The checker rejects a missing root file even if docs contains another changelog. Whether maintainers treat the root history as authoritative requires separate evidence. |
| CKSPEC-CL-002 | declared | script | The words are checked. Faithfulness to the Keep a Changelog categories is editorial. |
| CKSPEC-CL-003 | declared | script | Unreleased has no date. Every release heading needs a valid date in descending order. |
| CKSPEC-CL-004 | declared | script | The statement is checked. The checker does not parse every version number against the SemVer grammar. |
| CKSPEC-CL-005 | declared | script | Exactly one leading Unreleased heading is required. |
| CKSPEC-CL-006 | declared | honor-system | Rejecting raw commit logs cannot establish review. Review evidence must identify the exact text. |
| CKSPEC-CL-007 | declared | script | The check validates comparison endpoints without fetching the comparison page. |
| CKSPEC-ENF-001 | declared | script | Review which decisions can be automated. A list of checks cannot establish decision coverage. |
| CKSPEC-ENF-002 | declared | script | The ladder is data in the generator. Python does not make the top rung available for imports. |
| CKSPEC-ENF-003 | declared | script | The gap is a sentence in the mapping. The generator requires it. It does not prove the sentence is the real limit. |
| CKSPEC-ENF-004 | declared | script | Drift checks compare the audit with the mapping. Reviewers must identify missing decisions and assess coverage. |
| CKSPEC-ENF-005 | declared | script | Completeness is against the vendored id list. A spec release newer than that file is a drift this checkout must pick up on purpose. |
| CKSPEC-ENF-006 | declared | script | The generator checks that the proof field is present and that the named test exists. It does not re-run every violation test itself. |
| CKSPEC-ENF-007 | declared | script | The signal is automatic. Acting on it, by changing the spec or the tool, is still a separate decision. |
| CKSPEC-ENF-008 | declared | script | Anchors that are shell commands are named, not executed, by the generator. The unit tests execute the checks. |
| CKSPEC-ENF-009 | declared | script | The source release workflow compares the current manifest and requires the reference subject. Publishing requires an explicit dispatch on a version tag. |
| CKSPEC-ENF-010 | declared | script | The spec repository aggregates the committed report separately from this local check. |
| CKSPEC-ENF-011 | declared | script | The fixtures exercise owned and nested sources and tests. Other tools and unmarked copies remain unverified. |
| CKSPEC-OUT-001 | declared | test | The split is tested at the renderer. A command that bypasses it is caught by framework/checks/layers.py::direct_writes. |
| CKSPEC-OUT-002 | declared | test | Parser errors before a command resolves stay argparse text. Every command after that uses the renderer. |
| CKSPEC-OUT-003 | declared | test | The envelope is one function. A command that prints its own JSON would be a direct write and fail framework/checks/layers.py::direct_writes. |
| CKSPEC-OUT-004 | declared | test | argparse handles help and usage errors before loading settings. The version command uses normal audited output. Commands in this tree do not emit generated artifacts. |
| CKSPEC-OUT-005 | declared | linter | The linter sees imports. The script sees print and stdout writes. A write through a renamed builtin is outside both. |
| CKSPEC-OUT-006 | declared | test | The values come from a version file and from git. A dirty tree is reported. It is not compared to a published release. |
| CKSPEC-TEST-001 | declared | honor-system | Test-first order is not recoverable after the files exist. The rule is documented and unenforced. |
| CKSPEC-TEST-002 | declared | script | Statement coverage is the floor. Branch coverage is not configured. The .coveragerc file has no exclude_lines and no omit. |
| CKSPEC-TEST-003 | declared | script | pytest is the runner. import unittest is not a violation. A hand-rolled fake is not a mock generator and is not flagged. |
| CKSPEC-TEST-004 | declared | honor-system | Atomic commits cannot be proven from the current tree. The rule is documented and unenforced. |
| CKSPEC-TEST-005 | declared | test | The shared suite pins the revision used to build the application before the upgrade. |
| CKSPEC-UPD-001 | declared | test | A network remote that cannot be fetched in a few seconds is reported as unavailable. The notice does not guess a version. |
| CKSPEC-UPD-002 | declared | test | REWRITTEN_NAMES in framework/update.py is empty because this framework does not rewrite paths during an update. |
| CKSPEC-UPD-003 | declared | test | The command renders that dict. A reader still has the prose line as well. |
| CKSPEC-UPD-004 | declared | test | An unknown key fails at load. A dotted TOML key and a quoted key both name the same option. |
| CKSPEC-UPD-005 | declared | test | After forced interruption the owner may need to restore the previous tree and import record together. The shared consumer job exercises this documented procedure. |

## Honor system

- CKSPEC-AGENT-004: Matching English labels cannot establish whether a contributor can follow the instructions.
- CKSPEC-CL-006: Rejecting raw commit logs cannot establish review. Review evidence must identify the exact text.
- CKSPEC-TEST-001: Test-first order is not recoverable after the files exist. The rule is documented and unenforced.
- CKSPEC-TEST-004: Atomic commits cannot be proven from the current tree. The rule is documented and unenforced.
