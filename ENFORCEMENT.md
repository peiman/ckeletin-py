# Enforcement audit

These are declarations. Verification requires a run or review for the relevant source.

Generated from `framework/mapping.py` and `framework/spec-requirements.json`.
A rung below compile-time is recorded here. The requirement itself is unchanged.

| Requirement | Status | Enforcement | Gap |
| --- | --- | --- | --- |
| CKSPEC-AGENT-001 | declared | script | The checker can require the file and its section labels. It cannot judge whether the prose is true. |
| CKSPEC-AGENT-002 | declared | script | A provider instruction on the same line as CLAUDE.md is skipped with the cross-reference. That residual is reviewed, not hidden. |
| CKSPEC-AGENT-003 | declared | script | The checker sees the reference. It does not score whether a provider file repeats a rule in different words. |
| CKSPEC-AGENT-004 | declared | script | Section labels are checked. Completeness of every command description is editorial. |
| CKSPEC-AGENT-005 | declared | script | The absence of a second interface is an analysis of the tree. A new transport would be a new module, which this check does not forbid by name. |
| CKSPEC-AGENT-006 | declared | test | The catalog is a runtime registry. Registration completeness is a test, which is the strongest check this layout has. |
| CKSPEC-AGENT-007 | declared | script | Ownership is by path. A file added outside the classified set is dropped on init, which is safe and may surprise a new artifact until it is classified. |
| CKSPEC-ARCH-001 | declared | script | Python packages are directories. The checker sees the directories, not a build graph. |
| CKSPEC-ARCH-002 | declared | linter | Import Linter is a linter. Python has no compile-time visibility between these packages. |
| CKSPEC-ARCH-003 | declared | linter | The entry imports the command layer, and that layer imports argparse. A forbidden-import contract on the entry would treat that intended chain as a violation, so the entry is checked as source text. |
| CKSPEC-ARCH-004 | declared | script | Python does not give one distribution a crate boundary inside app.logic. The recorded check is one package. A second package fails the script. |
| CKSPEC-ARCH-005 | declared | linter | The guarantee is the linter, not the compiler. |
| CKSPEC-ARCH-006 | declared | script | The entry is small by inspection of its syntax tree. The checker does not measure what the called command does. |
| CKSPEC-ARCH-007 | declared | linter | Public-must-not-import-private is a linter contract. The planted fixture tests/fixtures/public_imports_private still uses its own app.private package. |
| CKSPEC-CL-001 | declared | script | The checker requires the file. It does not judge the importance of each entry. |
| CKSPEC-CL-002 | declared | script | The words are checked. Faithfulness to the Keep a Changelog categories is editorial. |
| CKSPEC-CL-003 | declared | script | Unreleased has no date. Every release heading needs a valid date in descending order. |
| CKSPEC-CL-004 | declared | script | The statement is checked. The checker does not parse every version number against the SemVer grammar. |
| CKSPEC-CL-005 | declared | script | Exactly one leading Unreleased heading is required. |
| CKSPEC-CL-006 | declared | honor-system | Rejecting raw commit logs cannot establish review. Review evidence must identify the exact text. |
| CKSPEC-CL-007 | declared | script | The check validates comparison endpoints without fetching the comparison page. |
| CKSPEC-ENF-001 | declared | script | Whether a decision can be automated is a judgment. The audit table shows what the gate actually runs. |
| CKSPEC-ENF-002 | declared | script | The ladder is data in the generator. Python does not make the top rung available for imports. |
| CKSPEC-ENF-003 | declared | script | The gap is a sentence in the mapping. The generator requires it. It does not prove the sentence is the real limit. |
| CKSPEC-ENF-004 | declared | script | The table is only as current as the last generate. The drift check is the guard. |
| CKSPEC-ENF-005 | declared | script | Completeness is against the vendored id list. A spec release newer than that file is a drift this checkout must pick up on purpose. |
| CKSPEC-ENF-006 | declared | script | The generator checks that the proof field is present and that the named test exists. It does not re-run every violation test itself. |
| CKSPEC-ENF-007 | declared | script | The signal is automatic. Acting on it, by changing the spec or the tool, is still a separate decision. |
| CKSPEC-ENF-008 | declared | script | Anchors that are shell commands are named, not executed, by the generator. The unit tests execute the checks. |
| CKSPEC-ENF-009 | declared | script | CI checks the reference release verdict. Publishing the source release is a separate step. |
| CKSPEC-ENF-010 | declared | script | The spec repository aggregates the committed report separately from this local check. |
| CKSPEC-ENF-011 | declared | script | The tests cover a nested checkout under app/. They do not prove every future scanner shares the helper. |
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

- CKSPEC-CL-006: Rejecting raw commit logs cannot establish review. Review evidence must identify the exact text.
- CKSPEC-TEST-001: Test-first order is not recoverable after the files exist. The rule is documented and unenforced.
- CKSPEC-TEST-004: Atomic commits cannot be proven from the current tree. The rule is documented and unenforced.
