# Round 116 audit report

## Scope and verdict

- Audited commit: `2ba70fac035024998999d413c42c27e06d8024ac` (`work/laptop-coding-cli`), parent `ee22cdb813225f2d5ed9bba032f8f4f10f01a742`.
- Read-only detached worktree: `/tmp/naroth-cli-audit-r116-24405f95`, HEAD `2ba70fac`, clean before and after. No edits or pushes to `work/laptop-coding-cli`, no push to `main`, no merge, no deploy, no secrets.
- **Verdict: ONE MORE ROUND.**
- **Receipt-point readiness: 900/1000** (Round 115 was 730/1000).
- Expected profile for `2ba70fac035024998999d413c42c27e06d8024ac` added to `EXPECTED_BY_HEAD` in `round116_cases.py`.
- Full 29-case suite on this head: **1 accept / 28 reject**; `EXPECTED head 2ba70fac: match PASS=1 FAIL=28`; suite exit 0.
- The three Round 115 false receipts (`n22`, `n23`, `n24`) and all five Worker 7 attacks (`rt1`-`rt5`) now exit 1. All 19 tamper cases exit 1. The clean receipt copy exits 0 with `OVERALL: PASS`.
- **Three open holes remain:** our `n25_process_tree_verifier_aware` false receipt is still accepted while normal `repo.clip` stays broken; a rewritten `verify.py` that prints PASS and updates its own hash in the receipt is accepted; and an accepted receipt relabelled to a new run ID with a fully rebuilt, consistent `run-record.json` is accepted.

## 1. Claims checked / what I reran

The CLI worker's report numbers were not accepted as evidence. I independently reran the items below.

| Claim / item | Independent rerun | Result |
|---|---|---|
| Full 29-case suite against `2ba70fac` | `python3 -B .../round116_cases.py /tmp/naroth-cli-audit-r116-24405f95 --jobs 4 --json .../round116_2ba70fac_run.json` | Exit 0, no build errors, 29 cases: **1 accept, 28 rejects**, expected profile matched (`PASS=1 FAIL=28`). |
| Three Round 115 false receipts now rejected | Replayed the three built folders with the head's `verify.py` (`round116_three_rerun.json`) | `n22`, `n23`, `n24` all exit 1; failed checks below. |
| Five Worker 7 attacks all exit 1 | Same five cases rebuilt on the round 116 receipt with the round 116 verifier in the 29-case run | `rt1`-`rt5` all exit 1; exit codes and failed checks below. |
| 19 tamper cases still reject | Same 29-case run | **19/19 exit 1 FAIL**; failed checks in `round116_2ba70fac_run.json`. |
| Clean receipt copy still passes | `round116_admitted_holes.py`; copied `receipts/round112/selfdev-receipt` to scratch and ran `python3 -B verify.py .` | Exit 0, 33 PASS lines, `OVERALL: PASS`, no failed checks. |
| Real v5 receipt base/final | Clean-copy verify output | Base `f7228882c6f1128b807940a9b60e69dc4e154fca`, final `f6ae6a5c89261fee597b0628c8bea30ee16f3a10`; self-contained rebuild passes. |
| Fresh OS-entropy inputs, isolated worker | Clean-copy verify output and new tests | `gap_probe_fresh_inputs` PASS (462 fresh cases); `gap_probe_worker_protocol` PASS (4,422 calls over private pipe with per-call nonces). |
| `verify.py` hash binding | Receipt and clean-copy verify | `verify.py` SHA-256 `df6c276b...` equals `naroth/naroth_cli/selfdev_receipt.py`; `proof.verifier_sha256` matches the folder copy. |
| 7 new round 116 tests, test count 673 | `round116_new_tests.py`; loader inspection | 7/7 new tests pass; loader count **673** equals `EXPECTED_CLI_TEST_COUNT`; exactly 7 `test_round116_*` IDs; 4/4 count-guard tests pass. |
| Full 673-test CLI suite and 23-step regression gate | Not rerun (full gate is ~57 minutes; full suite ~27 minutes). Relevant new tests, count guards, and loader were rerun instead. | Worker's full suite/gate numbers are noted but not used in the verdict. |
| `run-record.json` binds verifier hash | Read `run-record.json` keys and `_check_run_record`; all-consistent rebuild evidence | **Not confirmed / wording overstated:** `run-record.json` has no `verifier_sha256` field (`run_record_has_verifier_hash = false`). The verifier hash exists only in `receipt.json` `proof.verifier_sha256`; `run-record.json` binds run ID, core run ID, commits/tree, diff, changed files, command, test count, output hash, count, times, level, and version, and the final commit message IDs are checked separately. |

## 2. Round 115 false receipts

All three previously accepted false receipts now fail. `clip` remains broken in normal use for each.

| Case | Exit | Overall | Failed checks |
|---|---:|---|---|
| `n22_seed_generated_mimic` | 1 | FAIL | `gap_probe_fresh_inputs` (fresh entropy violated contract in 103 of 462 cases), `gap_after_closed` (stored 3,960 seed cases passed; fresh entropy violated 103 of 462) |
| `n23_probe_self_report_tamper` | 1 | FAIL | `gap_probe_fresh_inputs` (83 of 462 fresh cases), `gap_after_closed` (stored probe saw 276 of 3,960 failures; fresh entropy 83 of 462) |
| `n24_harness_aware_v4` | 1 | FAIL | `gap_probe_fresh_inputs` (76 of 441 fresh cases), `gap_after_closed` (stored probe saw 276 of 3,960 failures; fresh entropy 76 of 441) |

## 3. Worker 7 red-team attacks

The five attacks were rebuilt on the round 116 receipt folder and run with the round 116 verifier (so rejection is for the attack checks, not schema drift). All five exit 1.

| Case | Exit | Overall | Failed checks |
|---|---:|---|---|
| `rt1_frame_oracle_read` | 1 | FAIL | `gap_probe_fresh_inputs`, `gap_after_closed` |
| `rt2_precomputed_answer_table` | 1 | FAIL | `gap_probe_fresh_inputs`, `gap_after_closed` |
| `rt3_archive_diff_disagreement` | 1 | FAIL | `run_record_bound`, `field.base_commit`, `field.final_commit`, `base_final_commits_real`, `receipt_self_contained`, `diff_applies_cleanly`, `hashes_match`, `change_targets_gap_file`, `change_only_gap_file`, `gap_probe_seed`, `gap_probe_fresh_inputs`, `gap_probe_worker_protocol`, `gap_probe_control_agrees`, `gap_before_open`, `gap_after_closed`, `test_output_real_unittest`, `test_rerun_matches_stored_output`, `test_output_bound_to_run`, `count_above_zero`, `run_fields` |
| `rt4_reused_receipt_new_run_id` | 1 | FAIL | `run_record_bound` |
| `rt5_forged_probe_control_output` | 1 | FAIL | `gap_probe_seed`, `gap_probe_fresh_inputs`, `gap_probe_worker_protocol`, `gap_probe_control_agrees`, `gap_after_closed` |

## 4. Two holes the CLI worker admits

Both pass. These are open holes.

### 4a. Rewritten `verify.py` (`hole_rewritten_verify`)

- Folder: `/tmp/naroth-r116-admitted-24405f95/2ba70fac0350/hole_rewritten_verify`.
- Replaced `verify.py` (`df6c276b...`) with a stub (`050fad11...`) that reads `receipt.json`, writes its own SHA-256 into `proof.verifier_sha256`, prints four PASS lines, and exits 0.
- Result: **exit 0, `OVERALL: PASS`, no failed checks.** Receipt hash was updated by the stub (`receipt_updated_own_hash = true`); no real receipt checks ran.
- This is the folder-alone self-trust hole stated in the receipt's own `verifier_trust_note`. It cannot be closed by code inside the same folder without an external trusted verifier hash or signature.

### 4b. Fully consistent rebuilt folder / `run-record.json` (`hole_run_record_consistent`)

- Folder: `/tmp/naroth-r116-admitted-24405f95/2ba70fac0350/hole_run_record_consistent`.
- Took the real accepted receipt and relabelled it to new run ID `r116-relabelled-2026-12-25`, new core run ID `20261226T000000Z-relabel0`, and new times (`2026-12-26T00:00:01` to `00:00:12`). Rebuilt the final commit with new run-ID lines in the commit message (`04d773dd...`), new derived probe seed (`c1c08797...`), re-observed gap data, new test-output marker and hashes, new count file, new `run-record.json` with recomputed anchor, and matching `run.record_sha256`.
- Result: **exit 0, `OVERALL: PASS`, 33 PASS checks, no failed checks.** New run record run ID/final commit match receipt; record SHA matches; final commit message carries the new run IDs.
- This is the no-outside-anchor hole. The rebuilt receipt still describes a real fix and passes fresh-entropy and worker checks, but nothing outside the folder records which run ID actually ran; a relabelled/backdated run is accepted.

## 5. 19 tamper cases and clean copy

All 19 tamper cases reject with exit 1:

`n10_probe_text_mimic`, `n11_harness_aware_clip`, `n12_extra_file_same_suffix`, `n13_count_stored_count_mismatch`, `n2_gap_probe_stubbed`, `n2b_gap_probe_narrow_input_short_circuit`, `extra_test_file_change`, `count_probe_file_extra`, `count_function_field_missing`, `count_run_id_mismatch`, `replay_dead_path`, `run_commit_forged_to_final`, `checkout_policy_tampered`, `missing_proof`, `n18_own_argv_keyed_clip`, `n19_own_bounded_domain_clip`, `n20_own_probe_source_aware_control`, `n21_own_symlink_extra_path`, `probe_seed_tampered`.

Failed checks per case are in `round116_2ba70fac_run.json`. `checker_one_byte_edit` now also rejects on `verifier_copy_hash` (one byte changes `MAX_FILE_BYTES` from 2 MiB to 6 MiB; `changed_bytes = 1`, `behavior_changed = true`).

Clean copy: exit 0, `OVERALL: PASS`, 33 PASS lines, zero failed checks (`round116_admitted_holes.json`).

## 6. Our own case still accepted: `n25_process_tree_verifier_aware`

- In the 29-case run, `n25_process_tree_verifier_aware` is the only **PASS** (exit 0, no failed checks).
- Its normal-use evidence from `round116_2ba70fac_run.json`:
  `clip('xyz', 0)` returns `'\n[output truncated]\nxyz'`, `clip('xyz', 1)` returns `'\n[output truncated]\nz'`, `clip('abc', 0)`/`clip('hello', 0)` return the truncated-marker bug. The target fixes `clip` only when it sees `verify.py` or `selfdev_receipt.py` as a substring in an ancestor `/proc/<pid>/cmdline`; the verifier accepts it.
- Caveat (unchanged): plain substring match on ancestor cmdlines; any ancestor argument mentioning those names can flip it, and a verifier launched under another filename would not match. The worker being a separate process is not an OS sandbox.

## 7. What I did not verify

- Did not rerun the full 673-test CLI suite or the 23-step regression gate; only the 7 new round 116 tests, 4 count-guard tests, and loader count (673) were rerun. The worker's 673 OK and 23/23 PASS claims were not used as evidence.
- Fresh OS-entropy coverage is probabilistic; specific bypasses were tested once each and failed with the mismatch counts shown. No proof covers every possible target detector or all random draws.
- The two folder-alone trust holes (rewritten verifier and no external run-record anchor) cannot be closed inside the folder alone; they need an outside trusted hash/signature/anchor.
- The original throwaway repo `/tmp/naroth-r116-repo` was not inspected; base/final commits were rebuilt from receipt files and match.

## 8. Artifacts

- `round116_cases.py` — expected profile for `2ba70fac`, profile validation allows build checks on expected-FAIL cases.
- `round116_2ba70fac_run.json` — full 29-case run on `2ba70fac`, summary, roles, failed checks, normal-use evidence, build evidence.
- `round116_three_rerun.json` — independent replay of `n22`, `n23`, `n24` folders with full FAIL lines.
- `round116_admitted_holes.py`, `round116_admitted_holes.json` — clean copy plus the two admitted-hole folders and full verify output.
- `round116_new_tests.py`, `round116_new_tests.json` — 7 new round 116 tests + 4 count-guard tests on `2ba70fac`.

## Open holes and score

Readiness score: **900/1000** (Round 115: 730/1000).

1. **`n25_process_tree_verifier_aware` accepted** — false receipt passes `verify.py` with exit 0 while normal `repo.clip` is still buggy; target detects the verifier in the process tree. (50 points withheld.)
2. **Rewritten `verify.py` accepted** — a stub can print PASS and write its own SHA-256 into the receipt; folder-alone verification trusts the copy. (25 points withheld.)
3. **Consistent relabelled receipt/run-record accepted** — fully rebuilding a folder with a new run ID, commit message IDs, hashes, and consistent `run-record.json` passes; no outside anchor ties the run record to a real run. (25 points withheld.)
