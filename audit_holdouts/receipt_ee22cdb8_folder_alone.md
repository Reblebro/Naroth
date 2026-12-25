# Round 115 self-development receipt, folder alone, at ee22cdb8 (2026-12-25)

Target: `work/laptop-coding-cli` at `ee22cdb813225f2d5ed9bba032f8f4f10f01a742`.
Read-only audit from a detached worktree. No product edit.

Receipt folder: `receipts/round112/selfdev-receipt/` (6 files).
Only that folder was copied outside the repo. No other repo file was used in a
verification run. Network was cut with `unshare -rn` for every run.

## Exit codes

- Run 1: `cd /tmp/receipt-alone-1 && unshare -rn python3 verify.py .`
  -> exit **0**, `OVERALL: PASS`, 28 PASS / 0 FAIL, about 3 s.
- Run 2 (fresh copy): `cd /tmp/receipt-alone-2 && unshare -rn python3 verify.py .`
  -> exit **0**, `OVERALL: PASS`, 28 PASS / 0 FAIL. Output is identical to run 1.

## Receipt claim check

| Claim | Value | Result |
| --- | --- | --- |
| base commit | `40e1d4665cbbc61586ac29fc7a01ba81d7c574bc` | matches rebuilt base |
| final commit | `0e95e45e5d42eee0a764f95d48097dcf2c9f54d7` | matches rebuilt final |
| seed | `e1122a60` (full `e1122a60e47ab0f62f60f025ee4394d53dad8ed5ec21b369bc499f9e00efa6c2`) | matches |
| cases | 4,120 | verifier saw 4,120 at base and 4,120 at final |
| tests | 1 | verifier re-ran recorded unittest: `Ran 1 test(s)` and OK |
| counted calls | 3 | fresh-process count re-ran and saw 3 |
| folder bytes | 17,562,972 | sum of the 6 file sizes is 17,562,972; `du -sb` agrees |

Verifier key output:
- `PASS base_final_commits_real: base and final commits are real and base is an ancestor of final`
- `PASS receipt_self_contained: receipt rebuilt exact base and final commits from base-tree.tar.gz and commit metadata (exact git objects; no git replace, no synthetic commit)`
- `PASS gap_probe_seed: gap probe seed e1122a60... is derived from the base archive hash and run ID and generated 4120 base and 4120 final cases`
- `PASS gap_before_open: ... repo.clip violated the contract in 3 of 4120 independent cases ...`
- `PASS gap_after_closed: ... repo.clip passed all 4120 independent contract cases ...`
- `PASS test_output_real_unittest: re-ran recorded command on rebuilt final commit: exit 0, observed Ran 1 test(s) and OK`
- `PASS count_above_zero: fresh-process re-run observed 3 counted call(s), matching recorded 3`
- `PASS hashes_match: diff SHA, rebuilt changed file SHA-256 values, test output SHA, count output SHA, and rebuilt commit trees match`

## Tamper tests (one byte changed in a fresh copy)

| File | One-byte change | Exit | Result |
| --- | --- | --- | --- |
| `receipt.json` | base_commit last hex digit `c` -> `d` | 1 | FAIL (15 checks failed) |
| `change.diff` | `if n <= 0:` -> `if n <= 1:` | 1 | FAIL (13 checks failed) |
| `count.json` | `"count": 3` -> `"count": 4` | 1 | FAIL (3 checks failed) |
| `test-output.txt` | `OK\n` -> `OK \n` | 1 | FAIL (4 checks failed) |
| `base-tree.tar.gz` | flip bit in byte 1000 | 1 | FAIL (18 checks failed) |
| `verify.py` | docstring `folder.` -> `foldeR.` | **0** | **PASS (not detected)** |

Five of six tampered files fail the verifier. The exception is `verify.py`
itself: the verifier does not hash its own file, so an inert one-byte edit to
the verifier still exits 0. This is a real limit of folder-alone verification.
A full rewrite of `verify.py` would of course change the result; only the
trusted copy of the verifier can rule that out.

## Seed scheme

Formula in `verify.py`:

```
sha256("naroth-gap-probe-v4|" + base_tree_sha256 + "|" + run_id)
```

Both inputs are in `receipt.json`:
- `base_tree_sha256` = `ac1753906ec09ac5c75ab896b4d4c38345e7be8ed9a141155e524fb00b2d3333`
- `run_id` = `r115-selfdev-real-20261225`

Recomputed seed: `e1122a60e47ab0f62f60f025ee4394d53dad8ed5ec21b369bc499f9e00efa6c2`.
It matches the receipt seed. So the seed **can** be recomputed.

The probe cases **can** also be derived. `_generate_clip_inputs` uses
`random.Random(int(seed, 16))`, fixed word lists, and integer constants parsed
from `naroth/naroth_cli/repo.py` in `base-tree.tar.gz`. With the extracted base
tree it generated 40 texts and 102 limits. The probe runs 40 x 102 pairs plus
40 default-limit calls = 4,120 cases, which matches the receipt and the
verifier output.

This seed is not a secret. It binds the probe to the base archive hash and run
ID, and the case set is deterministic from receipt contents.

## Files

- `audit_holdouts/receipt_ee22cdb8_folder_alone.md`: this note.
- `audit_holdouts/receipt_ee22cdb8_folder_alone.json`: structured results,
  hashes, tamper exits, claim table and seed recomputation.

## What could not be checked

- Only this one receipt folder at `ee22cdb8` was checked.
- Tampering with `verify.py` itself is not detected when the change is inert.
  Folder-alone runs trust the verifier copy that is executed.
- The 17,562,972-byte claim was checked against the sum of the 6 receipt files
  (`du -sb` agrees). No separate CLI chat transcript was supplied here.
- Seed and case derivation were re-implemented from `verify.py`. This shows the
  cases are deterministic, not that the probe is strong against adversarial code.
