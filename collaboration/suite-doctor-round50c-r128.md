# Round 50c forward port for CLI head 5ce927b1 (r128)

- Base commit: `5ce927b1efbd379518b0e5779e350d3a94408f65` (`work/laptop-coding-cli`)
- Patch: `collaboration/suite-doctor-round50c-r128.patch`
- Source set: `collaboration/suite-doctor-round50c.patch` (round 50c)
- Preserved unchanged: `collaboration/suite-doctor-round50b.patch`, `collaboration/suite-doctor-round50c.patch`

## Forward-port choices

- Conflict: `naroth/test_boundary72.py`, hunk `@@ -23,4 +23,4 @@`, changing
  `a.upper()` to `a.swapcase()` in `test_unsupported_call`.
  At `5ce927b1` the line already uses `a.swapcase()`, so the hunk was dropped.
  The test behavior is already present, and the assertion is unchanged.
- No other conflicts: `naroth/native_repair95.py`, `naroth/test_native_repair95.py`,
  `naroth/test_selfdev_import97.py`, and the three `.pt` files apply cleanly.

## Verification on a fresh `git archive` of 5ce927b1

- `git apply --check`: exit 0
- `git apply`: exit 0
- Focused six modules: `Ran 40 tests in 0.587s`, `OK`
- Full suite before patch:
  `Ran 1661 tests in 2077.033s`, `FAILED (errors=14)`,
  `Summary: total=1661 passed=1647 failed=0 errors=14 skipped=0 time=2078.41s commit=5ce927b1efbd379518b0e5779e350d3a94408f65 dirty=no`
- Full suite after patch:
  `Ran 1671 tests in 1718.257s`, `OK`,
  `Summary: total=1671 passed=1671 failed=0 errors=0 skipped=0 time=1719.56s commit=5ce927b1efbd379518b0e5779e350d3a94408f65 dirty=yes`
- The 15 extra tests over the `2ba70fac` count are in `tests/test_naroth_cli.py`
  (673 to 688); the six focused modules match.

## Weight files on 5ce927b1

The head has no tracked `.gitignore`, `.gitattributes`, or active git hooks.
`git check-ignore` exits 1 for all three `.pt` paths. `git add --dry-run` would
add them normally without `-f`, then a normal commit would record them:
`naroth/neural76-output/digit-brain.pt`,
`naroth/neural77-output/router.pt`,
`naroth/trained76/digit-brain.pt`.
