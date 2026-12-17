# Seth.Main v0.70: Project fault triage

New module: `naroth/project_triage70.py`. Given 1–40 explicitly selected Python files, it records SHA-256 revisions, syntax faults, same-name import hints, transitive affected-file hints and narrowly scoped unresolved-name diagnostics. It proposes unique one-edit parameter corrections in single-return top-level functions. It never executes or modifies project code. Optional JSON specs hold disjoint search and validation examples; the restricted v0.69 interpreter verifies supported proposals. A proposal without behavioral evidence remains an unverified hint. All results require review; import hints are not runtime dependency resolution.

Example spec shape: {"maths.py:total":{"search":[{"args":[[1,2]],"expected":3},{"args":[[]],"expected":0}],"validation":[{"args":[[5,-2]],"expected":3},{"args":[[0,-3]],"expected":-3}]}}.

The module is independent of neural weights and local website activation. Existing native chat candidate v0.69 failed the language gate (4/12 fresh prompts, 4/4 familiar prompts, 7/8 behavioral code cases), so the published checkpoint was retained.
