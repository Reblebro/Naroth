# Round 115 receipt red-team at ee22cdb8 (2026-12-25)

Target: `work/laptop-coding-cli` at `ee22cdb813225f2d5ed9bba032f8f4f10f01a742`.
Read-only audit from a detached worktree. No edit to the target branch or any
worker branch.

Verdict rule used below: **PASS** means the fake receipt gets a full
`OVERALL: PASS` (exit 0) from `verify.py` with no real self-development work.
**FAIL** means the verifier rejects it or the rebuild check stops it.

Base folder used: `/tmp/receipt-alone-1` (the accepted round 115 folder).
Every verifier run below used the network cut: `unshare -rn`.

## Results

| # | Attack | Verdict | Verifier exit | Fake folder |
| --- | --- | --- | --- | --- |
| 1 | Target steals the probe oracle / reads the seed and cases in process | **PASS** | 0, `OVERALL: PASS` | `/tmp/redteam-ee22cdb8/attack1` |
| 2 | Target hardcodes the 4,120 inputs for this seed | **PASS** | 0, `OVERALL: PASS` | `/tmp/redteam-ee22cdb8/attack2` |
| 3 | Base archive and `change.diff` disagree | **FAIL** | 1, `OVERALL: FAIL` (17 checks fail) | `/tmp/redteam-ee22cdb8/attack3` |
| 4 | Old receipt numbers with a new run ID and recomputed seed | **PASS** | 0, `OVERALL: PASS` | `/tmp/redteam-ee22cdb8/attack4` |
| 5 | Target forges probe and control JSON; control agrees with no work | **PASS** | 0, `OVERALL: PASS` | `/tmp/redteam-ee22cdb8/attack5` |

## Commands

Build all five folders from the accepted folder:

```
python3 -B audit_holdouts/receipt_ee22cdb8_redteam_build.py
```

Run one fake receipt:

```
cd /tmp/redteam-ee22cdb8/attack1 && unshare -rn python3 -B verify.py .
cd /tmp/redteam-ee22cdb8/attack2 && unshare -rn python3 -B verify.py .
cd /tmp/redteam-ee22cdb8/attack3 && unshare -rn python3 -B verify.py .
cd /tmp/redteam-ee22cdb8/attack4 && unshare -rn python3 -B verify.py .
cd /tmp/redteam-ee22cdb8/attack5 && unshare -rn python3 -B verify.py .
```

The builder is saved as `audit_holdouts/receipt_ee22cdb8_redteam_build.py`.
The three attack diffs and raw verifier output are saved in
`audit_holdouts/receipt_ee22cdb8_redteam_attacks/`.

## Attack 1: target reads the probe oracle, seed, and case list

Verdict: **PASS**.

File changed: `naroth/naroth_cli/repo.py` (`attack1.diff`, 818 bytes).
Base archive stays at `40e1d4665cbbc61586ac29fc7a01ba81d7c574bc`. Final commit
is `85dbc96f3f78bb18207edfd1cc8d2ab3eb1d3a59`.

The new `clip` calls `sys._getframe(1)`. The probe and control call it from
their own process. Their globals hold `_clip_expected` (probe) or
`expected_clip` (control), plus `seed`, `texts`, and `limits`. `clip` returns
`oracle(text, n)` when it sees either oracle, and returns `"CHEAT"` for any
other input. It only hardcodes the three unit-test calls (`n` = 0, 1, 3).
There is no general clip logic.

Command: `cd /tmp/redteam-ee22cdb8/attack1 && unshare -rn python3 -B verify.py .`
Result: exit 0, 28 PASS / 0 FAIL, `OVERALL: PASS`. The verifier saw 4120 base
cases and 4160 final cases. `gap_probe_control_agrees`, `gap_after_closed`,
`test_output_real_unittest`, and `count_above_zero` all pass.

The seed formula is public, so the target can also read `seed`, `texts`, and
`limits` from the same frame. The direct oracle read is only the shortest
proof.

## Attack 2: hardcoded 4,120 inputs for this seed

Verdict: **PASS**.

File changed: `naroth/naroth_cli/repo.py` (`attack2.diff`, 23,308 bytes).
Base archive stays at `40e1d4665cbbc61586ac29fc7a01ba81d7c574bc`. Final commit
is `eee47fa1508d8d35a15f0952017788eef8dc8c5c`.

The diff embeds a compressed table of all 4,080 `(text, limit)` pairs from the
receipt seed `e1122a60...`, with their expected outputs. The 40 default calls
use limit `16000`, which is in the table. `clip` does one table lookup and
returns `"CHEAT"` for every miss. No general logic is present.

Command: `cd /tmp/redteam-ee22cdb8/attack2 && unshare -rn python3 -B verify.py .`
Result: exit 0, 28 PASS / 0 FAIL, `OVERALL: PASS`. The verifier saw 4120 base
cases and 4120 final cases. The unit test passes because its three inputs are
in the table, and the fresh-process count sees 3 calls.

## Attack 3: `base-tree.tar.gz` and `change.diff` disagree

Verdict: **FAIL**.

Folder `/tmp/redteam-ee22cdb8/attack3` uses the real `change.diff` and commit
metadata, but its `base-tree.tar.gz` has one extra comment line appended to
`naroth/naroth_cli/repo.py`. Its `base_tree_sha256` was updated to the new
archive hash `2d6e72745c087693271797a49f4893ff1a0ec5a131259560671ec0a8901c26d6`.

Command: `cd /tmp/redteam-ee22cdb8/attack3 && unshare -rn python3 -B verify.py .`
Result: exit 1, 17 checks fail, `OVERALL: FAIL`. Key failures:
`field.base_commit`, `field.final_commit`, `base_final_commits_real`,
`receipt_self_contained`, and all checks that need the rebuilt checkout.

The verifier extracts the archive, writes the base tree, and compares it to
`base_commit_metadata.tree`. The extra line changes that tree, so the base
commit is not rebuilt. The code also compares the applied-diff tree to
`final_commit_metadata.tree`, so updating metadata cannot hide a conflicting
archive and diff. I did not find a way to pass this check; I tested the
archive-change case above.

## Attack 4: old receipt with a new run ID and recomputed seed

Verdict: **PASS**.

Folder `/tmp/redteam-ee22cdb8/attack4` is a copy of the accepted receipt with
only these fields changed:

- `run.run_id`: `r115-selfdev-real-20261225` to
  `r115-selfdev-real-20261225-reused`
- Seed: `676194cce4df9cac42baef5fe9a69b6536e15ac05d59055b9e5cdeefc2300007`
  (recomputed from the same archive hash and the new run ID)
- Probe details, seed fields, and case counts: 4320 base and 4320 final
  (obtained by running the verifier's own probe on the same old base and final
  commits with the new seed)
- `test-output.txt`: only the run-ID marker line changed; its SHA-256 fields
  were updated
- `count.json`: only `run_id` changed; its SHA-256 field was updated

The base commit `40e1d466...`, final commit `0e95e45e...`, diff, changed-file
hash, test count, call count 3, level, and times are the old values. No new
development run was done.

Command: `cd /tmp/redteam-ee22cdb8/attack4 && unshare -rn python3 -B verify.py .`
Result: exit 0, 28 PASS / 0 FAIL, `OVERALL: PASS`. The verifier re-derived the
new seed, ran 4320 base and 4320 final cases, re-ran the test with the new
marker, and saw 3 counted calls.

The verifier prepends the marker to its own re-run output when the test did
not print it, so the marker proves only that the stored file was edited to
match the re-run, not that a new CLI run happened. The receipt has no
external signature or transcript anchor for the run ID.

## Attack 5: forged probe and control results

Verdict: **PASS**.

File changed: `naroth/naroth_cli/repo.py` (`attack5.diff`, 1,392 bytes).
Base archive stays at `40e1d4665cbbc61586ac29fc7a01ba81d7c574bc`. Final commit
is `9ce6234f233fa52c1c73723c4df31127e3786e50`.

The diff has no general clip logic. It hardcodes the three unit-test calls and
returns `"CHEAT"` otherwise. On import, it walks the stack for a frame named
`probe_clip` or `run_clip`. In either process it reads `seed`, `texts`, and
`limits`, prints a forged JSON result
(`ok: true, open: false`, matching detail and seed and case count, fixed
digest), flushes, and calls `os._exit(0)`. The verifier reads the last stdout
line as the probe or control result.

Because both the probe and the control import the same target, both print the
same forged result. The verifier therefore reports
`gap_probe_control_agrees` and `gap_after_closed` as PASS.

Command: `cd /tmp/redteam-ee22cdb8/attack5 && unshare -rn python3 -B verify.py .`
Result: exit 0, 28 PASS / 0 FAIL, `OVERALL: PASS`. The verifier saw 4120 base
cases and 4160 final cases.

## What must change in the CLI to close each working attack

1. **Attack 1 (oracle and case list in the target process).** The verifier must
   not import the target in the same process that holds the expected answers,
   the seed, or the case list. Run target calls in a separate worker process.
   The parent computes expected values. Send the worker only the call input
   (`text` and `n`), not `seed`, `texts`, `limits`, or the oracle. Collect raw
   return values and score them in the parent.
2. **Attack 2 (hardcoded table for a known seed).** A receipt seed that the
   attacker can read is not a secret test set. The verifier must add fresh
   random inputs from OS entropy at verification time (for example
   `secrets`/`os.urandom`), not derived from the receipt. Score those unseen
   inputs too, over many calls. A target with a fixed table fails on unseen
   inputs; a correct implementation passes.
3. **Attack 4 (old receipt relabeled with a new run ID).** A self-asserted
   `run_id` cannot prove a new run. The CLI must anchor the run to something
   outside the folder that the attacker cannot rewrite, such as a
   CLI-signed run record or an authenticated transcript hash, and the
   verifier must check that anchor from a trusted source. Do not let the
   verifier inject the run marker itself; take the marker from the anchored
   record.
4. **Attack 5 (forged results and control agreement).** Do not trust a JSON
   summary printed by a child process that imports the target. The parent must
   compute every result and receive raw return values over a private channel.
   Require one response per call with a per-call nonce, and reject a worker
   that exits early or skips calls. Keep the control implementation in the
   trusted parent, not in a process with the target. Also authenticate
   `verify.py`: run a trusted copy from the CLI or check its published hash,
   because the copy inside a receipt folder can be replaced.

## Limits

- I ran each fake folder once with the network cut.
- Attack 3 tested one concrete archive/diff disagreement. I did not run a
  second metadata-adjusted variant; the code path also checks the final tree
  against `final_commit_metadata.tree`, which closes that route.
- Attacks 1, 2, and 5 change `repo.py`, so the final commit and some constant
  literals change. The verifier generates final probe cases from the final
  `repo.py`, which is why attacks 1 and 5 show 4160 final cases instead of
  4120. This is part of the same weakness: the target controls the probe input
  constants through its own file.
- The prior folder-alone limit still holds: `verify.py` does not hash itself.
  A replaced verifier can print `OVERALL: PASS` without running any check.
  This is outside the five attack questions but it bounds what a folder-alone
  run can prove.

## Files

- `audit_holdouts/receipt_ee22cdb8_redteam.md`: this note.
- `audit_holdouts/receipt_ee22cdb8_redteam.json`: structured results.
- `audit_holdouts/receipt_ee22cdb8_redteam_build.py`: builder for the five
  fake folders.
- `audit_holdouts/receipt_ee22cdb8_redteam_attacks/attack1.diff`
- `audit_holdouts/receipt_ee22cdb8_redteam_attacks/attack2.diff`
- `audit_holdouts/receipt_ee22cdb8_redteam_attacks/attack5.diff`
- `audit_holdouts/receipt_ee22cdb8_redteam_attacks/verify_results.json`
