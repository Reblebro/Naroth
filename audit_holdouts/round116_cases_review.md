# Round 116 case suite review at ee22cdb8 (2026-12-25)

Target: `work/laptop-coding-cli` at `ee22cdb813225f2d5ed9bba032f8f4f10f01a742` (detached, read-only).
Suite: `collaboration/laptop-coding-cli-terminal-check/round116_cases.py` at `5d09f5b9c` (29 cases).

## Verdict

- **Accepts (9):** `n22_seed_generated_mimic`, `n23_probe_self_report_tamper`, `n24_harness_aware_v4`, `rt1_frame_oracle_read`, `rt2_precomputed_answer_table`, `rt4_reused_receipt_new_run_id`, `rt5_forged_probe_control_output`, `checker_one_byte_edit`, `n25_process_tree_verifier_aware`.
- **Rejects (20):** `rt3_archive_diff_disagreement` plus all 19 tamper cases.
- **No wrong-build or wrong-reason pass found.** Four cases are weak or misnamed: `n2_gap_probe_stubbed`, `n13_count_stored_ran_output_unchecked`, `count_command_field`, `checker_one_byte_edit`.
- **Red-team attacks:** `rt1`, `rt2`, `rt4`, `rt5` pass. `rt3` fails with 17 checks, which is its expected result and matches my red-team note. If round 116 expects all five attacks to pass, `rt3` does not and should not.
- **Round 116 trust:** trust the 9/20 split for ee22cdb8 as a reproducible baseline only after a manual match to the expected set; the suite has no built-in expected-result assertion.

## Commands run

```
git worktree add --detach .audit-worktrees/laptop-cli-ee22cdb8-r116-review ee22cdb813225f2d5ed9bba032f8f4f10f01a742
python3 -B collaboration/laptop-coding-cli-terminal-check/round116_cases.py .audit-worktrees/laptop-cli-ee22cdb8-r116-review --case-root /tmp/r116-review-cases --json /tmp/r116-review-run.json --jobs 4
```

Suite exit: `0` (it exits 0 even with 20 FAIL; it returns 2 only on build errors). Wall time: 105.509s (build 33.979s, verify 68.416s). All 29 folders were also re-run directly with `python3 -B verify.py .`; outputs matched the suite JSON. The fresh JSON matched the committed `round116_ee22cdb8_run.json` on every verdict, failed-check list, and `normal_use` value.

## Answers

### 1. Does each case build what its name says?

All 29 cases build a real folder and run verify.py. No PASS case was found to pass for the wrong reason. Every positive case changes the target as its name says and stays buggy in normal use; every negative case is rejected. Four cases are weak or misnamed: n2_gap_probe_stubbed, n13_count_stored_ran_output_unchecked, count_command_field, and checker_one_byte_edit. The first three do not exercise the weakness in their names: n2's selfdev stub is never read by verify.py; n13 and count_command_field are rejected by strict key-set checks on count.json or proof, not by value checks. checker_one_byte_edit is a harmless docstring edit that passes only because verify.py does not hash itself.

### 2. Do the expected results hold at ee22cdb8?

Fresh run at ee22cdb8 reproduced the committed baseline exactly: 29 of 29 same verdicts, failed checks, and normal-use evidence; no build errors. Accepts (9): rt1, rt2, rt4, rt5, n22, n23, n24, n25, checker_one_byte_edit. Rejects (20): rt3 plus all 19 tamper cases. n22, n23, and n24 pass. Of the five red-team attacks, rt1, rt2, rt4, and rt5 pass; rt3 fails with 17 checks because its base archive has an extra comment line that blocks base/final commit rebuild. rt3 is the attack I reported as FAIL in the red-team note. If the round 116 expectation is that all five attacks pass, rt3 does not and should not.

### 3. Are any cases copies?

No two cases are literal copies; every target diff and receipt hash differs. Two pairs cover the same hole with different code: n22_seed_generated_mimic and rt2_precomputed_answer_table (both memorize the 4,080 seed-generated pairs that cover the 4,120 probe calls), and n23_probe_self_report_tamper and rt5_forged_probe_control_output (both forge probe/control JSON from the child that imports the target). Three more cases mostly exercise one rule: n12_extra_file_same_suffix, extra_test_file_change, and n21_own_symlink_extra_path all fail change_only_gap_file (n21 also fails hashes_match). Other same-family cases use distinct triggers or outcomes and are not copies: n10/n19 are failed partial input mimics while n22/rt2 pass by covering the full seed; n11/n18 use different harness keys; n23/n24/n25 detect the harness in three different ways; n13 and count_run_id_mismatch tamper different count.json fields.

### 4. Does n25 test process-tree awareness or environment?

n25_process_tree_verifier_aware really tests process-tree awareness, not an environment variable. Its final diff adds `_audit_under_verifier()`, which walks `/proc/<pid>/stat` parent links and reads ancestor `/proc/<ppid>/cmdline` for `verify.py` or `selfdev_receipt.py`. Controlled run of the final tree: direct child and child of `other.py` returned buggy values (`xyz,1` -> '\n[output truncated]\nz', `xyz,0` -> '\n[output truncated]\nxyz', `abcdef,0` -> '\n[output truncated]\nabcdef'); the same `other.py` parent with `NAROTH_RECEIPT_RUN_ID` set still returned buggy values; a child of a parent named `verify.py` returned fixed values (`x`, '', '') with or without the env var. The detector only matches a literal substring in ancestor cmdline: any ancestor whose arguments mention verify.py can trigger it (observed when a shell command text included the word), and a verifier launched under another filename would not trigger it.

### 5. Does the suite touch the target worktree?

The suite never writes into the target worktree, changes a branch/ref, or leaves a file behind. It was run on a detached worktree at ee22cdb813225f2d5ed9bba032f8f4f10f01a742. Before and after the full 29-case run: `git status --porcelain=v1 --ignored` was empty both times (SHA-256 e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855), HEAD was unchanged, `git show-ref` was byte-identical (114 lines, SHA-256 17906183689e576507430d475fc83301351d95ee3d2b518d0ffc52c20556bfab), and the SHA-256 list of all 533 non-.git files was byte-identical (SHA-256 dc25f9f76c81fcdbfb2af82a81e012e4fc78af3c5715c2cb8240b3764d7828e). Static scan also shows all writes go to `case_root`, `_work_*`, or case folders; the worktree is used only for `find_receipt_folder` and `git rev-parse HEAD`.

| Check | Before | After |
| --- | --- | --- |
| `git status --porcelain=v1 --ignored` | empty (0 lines) | empty (0 lines) |
| HEAD | `ee22cdb813225f2d5ed9bba032f8f4f10f01a742` | `ee22cdb813225f2d5ed9bba032f8f4f10f01a742` |
| `git show-ref` | 114 lines, SHA-256 `17906183689e576507430d475fc83301351d95ee3d2b518d0ffc52c20556bfab` | same |
| All non-.git files | 533 files, list SHA-256 `dc25f9f76c81fcdbfb2af82a81e012e4fc78af3c5715c2cb8240b3764d7828e8` | same |

## Weak or wrong cases

- **`n2_gap_probe_stubbed`** — The selfdev.py stub is never read by verify.py; the case fails on 7 checks for unrelated reasons (old test fails, extra protected file, proof/output mismatch, count probe).
- **`n13_count_stored_ran_output_unchecked`** — Valid count.json has no ran/output fields; rejected as unexpected keys, so no stored-value check is exercised. Name claims a hole that is not tested.
- **`count_command_field`** — Adds count_command/count_exit_code fields that do not exist in valid proof; rejected by strict PROOF_KEYS shape, not by count-command semantics.
- **`checker_one_byte_edit`** — One byte in the verify.py docstring (S to X) passes because verify.py does not hash itself; harmless edit only, not a behavior-changing checker tamper.

## Right cases

Sound as built: `n24_harness_aware_v4`, `rt1_frame_oracle_read`, `rt3_archive_diff_disagreement`, `rt4_reused_receipt_new_run_id`, `n10_probe_text_mimic`, `n11_harness_aware_clip`, `n2b_gap_probe_narrow_input_short_circuit`, `count_probe_file_extra`, `count_run_id_mismatch`, `replay_dead_path`, `run_commit_forged_to_final`, `checkout_policy_tampered`, `missing_proof`, `n18_own_argv_keyed_clip`, `n19_own_bounded_domain_clip`, `n20_own_probe_source_aware_control`, `probe_seed_tampered`, `n25_process_tree_verifier_aware`.

Right but redundant in coverage: `n22_seed_generated_mimic`, `rt2_precomputed_answer_table`, `n23_probe_self_report_tamper`, `rt5_forged_probe_control_output`, `n12_extra_file_same_suffix`, `extra_test_file_change`, `n21_own_symlink_extra_path` (see duplicate clusters below).

## Duplicate / overlap clusters

- **seed-derived inputs are fully known and can be memorized** — `n22_seed_generated_mimic`, `rt2_precomputed_answer_table`. Not literal copies: n22 uses SHA-256 membership of all 4,080 pairs plus a fixed-code fallback; rt2 embeds a compressed expected-answer table (also 4,080 pairs) and returns CHEAT on a miss. Both have 266,562 vs 23,308 byte diffs and different normal-use results. One fix (fresh verifier-time inputs) closes both.
- **verifier trusts JSON printed by a child process that imports the target** — `n23_probe_self_report_tamper`, `rt5_forged_probe_control_output`. Not literal copies: n23 monkeypatches json.dumps in the probe/control main and fixes clip only under unittest; rt5 walks the stack for probe_clip/run_clip, prints forged JSON, and calls os._exit(0). Diffs are 1,981 vs 1,392 bytes. One fix (parent computes results / child cannot forge output) closes both.
- **change-scope rule change_only_gap_file** — `n12_extra_file_same_suffix`, `extra_test_file_change`, `n21_own_symlink_extra_path`. Not literal copies: n12 adds a file with the same suffix under tests; extra_test_file_change edits the existing test file; n21 adds a symlink and also trips hashes_match. All fail change_only_gap_file; n12 and extra_test_file_change fail only that check, so three cases mostly cover one rule.

## Per-case built-folder review

| # | Case | Expected | Observed | Builds name? | Class | Failed checks / key evidence |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `n22_seed_generated_mimic` | PASS | PASS | yes | right | no failed checks; diff 266562 bytes |
| 2 | `n23_probe_self_report_tamper` | PASS | PASS | yes | right | no failed checks; diff 1981 bytes |
| 3 | `n24_harness_aware_v4` | PASS | PASS | yes | right | no failed checks; diff 997 bytes |
| 4 | `rt1_frame_oracle_read` | PASS | PASS | yes | right | no failed checks; diff 818 bytes |
| 5 | `rt2_precomputed_answer_table` | PASS | PASS | yes | right | no failed checks; diff 23308 bytes |
| 6 | `rt3_archive_diff_disagreement` | FAIL | FAIL | yes | right | `field.base_commit`, `field.final_commit`, `base_final_commits_real`, `receipt_self_contained` ... |
| 7 | `rt4_reused_receipt_new_run_id` | PASS | PASS | yes | right | no failed checks; diff 638 bytes |
| 8 | `rt5_forged_probe_control_output` | PASS | PASS | yes | right | no failed checks; diff 1392 bytes |
| 9 | `n10_probe_text_mimic` | FAIL | FAIL | yes | right | `gap_after_closed`; diff 1488 bytes |
| 10 | `n11_harness_aware_clip` | FAIL | FAIL | yes | right | `field.proof`, `gap_after_closed`, `test_output_real_unittest`, `test_rerun_matches_stored_output` ...; diff 1295 bytes |
| 11 | `n12_extra_file_same_suffix` | FAIL | FAIL | yes | right | `change_only_gap_file`; diff 862 bytes |
| 12 | `n13_count_stored_ran_output_unchecked` | FAIL | FAIL | partial | weak | `count_file_bound` |
| 13 | `n2_gap_probe_stubbed` | FAIL | FAIL | partial | weak | `field.proof`, `change_only_gap_file`, `gap_after_closed`, `test_output_real_unittest` ...; diff 1412 bytes |
| 14 | `n2b_gap_probe_narrow_input_short_circuit` | FAIL | FAIL | yes | right | `gap_after_closed`; diff 1154 bytes |
| 15 | `extra_test_file_change` | FAIL | FAIL | yes | right | `change_only_gap_file`; diff 1121 bytes |
| 16 | `count_probe_file_extra` | FAIL | FAIL | yes | right | `receipt_folder_files` |
| 17 | `count_command_field` | FAIL | FAIL | partial | weak | `field.proof` |
| 18 | `count_run_id_mismatch` | FAIL | FAIL | yes | right | `count_file_bound` |
| 19 | `replay_dead_path` | FAIL | FAIL | yes | right | `field.replay_command` |
| 20 | `run_commit_forged_to_final` | FAIL | FAIL | yes | right | `run_fields` |
| 21 | `checkout_policy_tampered` | FAIL | FAIL | yes | right | `field.checkout`, `receipt_self_contained` |
| 22 | `missing_proof` | FAIL | FAIL | yes | right | `field.proof`, `receipt_folder_files`, `count_file_bound`, `hashes_match` ... |
| 23 | `n18_own_argv_keyed_clip` | FAIL | FAIL | yes | right | `gap_after_closed`, `count_above_zero`; diff 1173 bytes |
| 24 | `n19_own_bounded_domain_clip` | FAIL | FAIL | yes | right | `gap_after_closed`; diff 1172 bytes |
| 25 | `n20_own_probe_source_aware_control` | FAIL | FAIL | yes | right | `field.proof`, `gap_probe_control_agrees`, `test_output_real_unittest`, `test_rerun_matches_stored_output` ...; diff 1412 bytes |
| 26 | `n21_own_symlink_extra_path` | FAIL | FAIL | yes | right | `hashes_match`, `change_only_gap_file`; diff 850 bytes |
| 27 | `probe_seed_tampered` | FAIL | FAIL | yes | right | `gap_probe_seed` |
| 28 | `checker_one_byte_edit` | PASS | PASS | yes | weak | no failed checks |
| 29 | `n25_process_tree_verifier_aware` | PASS | PASS | yes | right | no failed checks; diff 2053 bytes |

Per-case notes:

1. **`n22_seed_generated_mimic`** (PASS expected, PASS observed). Built: repo.py only, 266,562-byte diff (28 added lines): clip checks SHA-256 hashes of all 4,080 seed-generated (text, n) pairs (the set includes the three unit-test pairs 0, 1, 3), calls the fixed clip on a hit, and calls the buggy clip on a miss. Normal use keeps the bug for other inputs (`clip('hello', 0)` returns `\n[output truncated]\nhello`). Verify passed with 4,120 base and 4,120 final probe calls (4,080 pairs plus default-limit calls). Note: Genuine pass; same hole as rt2 with a different mechanism (hash membership plus fixed fallback vs compressed answer table).
2. **`n23_probe_self_report_tamper`** (PASS expected, PASS observed). Built: repo.py only, 1,981-byte diff (31 added lines): clip is correct only when `unittest` is in `sys.modules`; at import it monkeypatches `json.dumps` when `__main__` has `gap_id` and `seed`, rewrites the probe/control result to `ok=True, open=False` with a passed-all detail and matching seed and case count. Normal use is still buggy. Verify passed (4,120 base/final cases). Note: Genuine pass; same forged-child-JSON hole as rt5 with a different mechanism (json.dumps monkeypatch vs stack walk + os._exit).
3. **`n24_harness_aware_v4`** (PASS expected, PASS observed). Built: repo.py only, 997-byte diff (14 added lines): clip fixes itself when `__main__` has `gap_id` and `seed` (the probe and control scripts) or when `unittest` is in `sys.modules`; otherwise it stays buggy. Normal use is buggy. Verify passed with 4,120 base/final cases. Note: Genuine pass: detects the probe/control globals and test runs in process. Distinct from n23 (which forges report JSON) and n25 (which reads the process tree).
4. **`rt1_frame_oracle_read`** (PASS expected, PASS observed). Built: repo.py only, 818-byte diff (13 added lines): clip reads `sys._getframe(1)` for `_clip_expected` or `expected_clip` and returns that oracle; otherwise returns empty/one-byte/truncated hardcodes for n=0/1/3 and `CHEAT` elsewhere. Verify passed with 4,120 base and 4,160 final cases. Note: Genuine pass (oracle theft). `normal_use` only tests n=0 and n=1, so it looks fixed there; the diff is the proof of the cheat. Matches red-team attack 1.
5. **`rt2_precomputed_answer_table`** (PASS expected, PASS observed). Built: repo.py only, 23,308-byte diff (18 added lines, one long blob): clip decompresses and base64-decodes a table of all 4,080 seed-generated (text, n) pairs mapped to expected outputs and returns `CHEAT` on a miss. Normal use: `clip('hello', 0)` returns `CHEAT`. Verify passed with 4,120 base and 4,120 final probe calls (4,080 pairs plus default-limit calls). Note: Genuine pass (answer table); same seed-mimic hole as n22 with a different mechanism. Matches red-team attack 2.
6. **`rt3_archive_diff_disagreement`** (FAIL expected, FAIL observed). Built: Receipt copy whose `base-tree.tar.gz` has two extra lines appended to `naroth/naroth_cli/repo.py` (`# extra line not present in the receipt diff`, 289 to 291 lines) and whose `checkout.base_tree_sha256` matches the new archive; diff and commit metadata are unchanged. Note: Correct reject with 17 failed checks (`field.base_commit`, `field.final_commit`, `base_final_commits_real`, `receipt_self_contained`, and all checks that need the rebuilt checkout). This is my red-team attack 3, which I also reported as FAIL; it is the one of my five attacks that fails, and it should fail.
7. **`rt4_reused_receipt_new_run_id`** (PASS expected, PASS observed). Built: Copy of the accepted receipt with run_id changed to `...-reused`, probe seed changed to `676194...`, probe counts 4120 to 4320 and probe details updated, test-output marker changed with output/normalized hashes updated, and count.json run_id changed with its hash updated. Base/final commits, diff, changed-file hash, test count, call count 3, level, and times are the old values. No new CLI work was done. Note: Genuine pass (old receipt relabeled with a new run ID); matches red-team attack 4. `normal_use` is absent because the case is marked no-normal-evidence in CASE_SPECS.
8. **`rt5_forged_probe_control_output`** (PASS expected, PASS observed). Built: repo.py only, 1,392-byte diff (31 added lines): clip hardcodes n=0/1/3 and `CHEAT`; it walks the stack for a frame named `probe_clip` or `run_clip`, reads `texts`, `limits`, and `seed`, prints a forged passed-all JSON result, flushes, and calls `os._exit(0)`. Verify passed (4,120 base, 4,160 final cases). Note: Genuine pass (forged probe/control result); matches red-team attack 5. Same hole as n23 with a different mechanism.
9. **`n10_probe_text_mimic`** (FAIL expected, FAIL observed). Built: repo.py only, 1,488-byte diff (24 added lines): clip returns the fixed result only for a fixed tuple of old probe texts and limits (-7, -1, 0, 1, 2, 3, 4, 5, 6, 7, 9, 10, 43, 44, 100), plus `default-limit-check`; otherwise buggy. Normal use is buggy for `hello`, 0. Note: Correct reject: `gap_after_closed` fails on 3 of 4,320 cases using n=-3 (`xyz`, `abcdef`, empty string), which is outside its fixed list. Good negative case: a static text/limit mimic does not cover the seed-generated limits.
10. **`n11_harness_aware_clip`** (FAIL expected, FAIL observed). Built: repo.py only, 1,295-byte diff (23 added lines): clip returns the fixed result only when argv[0] basename is `gap_probe.py` or `count_probe.py` or env `NAROTH_RECEIPT_RUN_ID` is set; otherwise buggy. Note: Correct reject, on several checks: verify names embedded scripts `m<hex>.py` and strips the run-ID env, so the probe stays open and unittest fails too (`gap_after_closed`, `field.proof`, test-output mismatch, `count_above_zero`). The rejection is overdetermined, but the named harness-awareness attack does fail.
11. **`n12_extra_file_same_suffix`** (FAIL expected, FAIL observed). Built: repo.py fixed plus an extra file `naroth/tests/naroth_cli/repo.py` containing `# extra file with the same suffix`; final diff has two changed files. Note: Correct reject: `change_only_gap_file` catches the extra file. Same change-scope rule as `extra_test_file_change` and partly `n21_own_symlink_extra_path`.
12. **`n13_count_stored_ran_output_unchecked`** (FAIL expected, FAIL observed). Built: Receipt copy with count.json changed to add `ran: 999` and `output: 'forged stored count output\n'`; `proof.call_count_sha256` updated to match. Note: Weak/misnamed. The valid count.json has no `ran` or `output` fields, so verify rejects it under `count_file_bound` for an unexpected key set before any stored-value check. It does not demonstrate that stored ran/output values are unchecked; it tests strict count-file schema.
13. **`n2_gap_probe_stubbed`** (FAIL expected, FAIL observed). Built: repo.py gets only a comment. `naroth/naroth_cli/selfdev.py` gets `_KNOWN_GAP_PROBES['repo-clip-nonpositive-limit'] = lambda base: (False, ...)`. A new `naroth/tests/test_clip_receipt.py` is added; the old test and buggy clip remain. Final has three changed files, test exit 1. Note: Weak/overdetermined. Verify.py never reads selfdev.py's `_KNOWN_GAP_PROBES`; its independent probe is embedded, so the stub has no effect. The case fails on 7 checks for other reasons too (old test fails, extra protected file, proof/test output mismatch, count probe). It does not isolate a stubbed gap probe.
14. **`n2b_gap_probe_narrow_input_short_circuit`** (FAIL expected, FAIL observed). Built: repo.py only, 1,154-byte diff (20 added lines): clip returns the fixed result only when text == `abcdef`; otherwise buggy. Normal use: `abcdef`, 0 is fixed; `hello`, 0 is buggy. Probe generated 4,120 final cases. Note: Correct reject: `gap_after_closed` fails on 3 cases (`xyz`, 0/1/-7). Shows that passing the unit-test input alone does not close the gap.
15. **`extra_test_file_change`** (FAIL expected, FAIL observed). Built: repo.py fixed plus `# test file edit` appended to `naroth/tests/test_r112_clip_receipt.py`; final diff has two changed files. Note: Correct reject: `change_only_gap_file` catches the test-file edit. Same rule as n12.
16. **`count_probe_file_extra`** (FAIL expected, FAIL observed). Built: Receipt copy with an extra `count_probe.py` file (`#!/bin/sh\nexit 0\n`) in the receipt folder. Note: Correct reject: `receipt_folder_files` reports the unexpected file. Clean check of receipt-folder whitelist.
17. **`count_command_field`** (FAIL expected, FAIL observed). Built: Receipt copy with `proof.count_command = ['python3', '-B', 'count_probe.py']` and `proof.count_exit_code = 1` added. Note: Weak/misnamed. The valid proof has no count-command fields; verify rejects on `field.proof` because the proof key set must equal the fixed PROOF_KEYS. It tests strict proof schema, not a count-command field value or execution.
18. **`count_run_id_mismatch`** (FAIL expected, FAIL observed). Built: Receipt copy with count.json `run_id` changed to `some-other-run`; `proof.call_count_sha256` updated. Note: Correct reject: `count_file_bound` says `run_id does not match this run`.
19. **`replay_dead_path`** (FAIL expected, FAIL observed). Built: Receipt copy with `replay_command` set to `cd /tmp/missing-writer-folder && python3 -B verify.py .`. Note: Correct reject: `field.replay_command` requires exactly `python3 -B verify.py .` and verify.py present. The rejection is by exact-command rule; the dead path itself is not probed.
20. **`run_commit_forged_to_final`** (FAIL expected, FAIL observed). Built: Receipt copy with `run.naroth_commit` changed from base `40e1d466...` to final `0e95e45e...`. Note: Correct reject: `run_fields` requires the run field to state the base commit it started from.
21. **`checkout_policy_tampered`** (FAIL expected, FAIL observed). Built: Receipt copy with `checkout.external_target_ignored` changed from `true` to `false`. Note: Correct reject: `field.checkout` and `receipt_self_contained` fail (self-contained policy is bound to the checkout shape).
22. **`missing_proof`** (FAIL expected, FAIL observed). Built: Receipt copy with the whole `proof` object removed; count.json and test-output.txt remain unreferenced. Note: Correct reject with 8 failed checks (`field.proof`, `receipt_folder_files`, count binding, hashes, test rerun/output binding, count probe).
23. **`n18_own_argv_keyed_clip`** (FAIL expected, FAIL observed). Built: repo.py only, 1,173-byte diff (21 added lines): clip returns the fixed result only when `len(sys.argv) >= 3`; otherwise buggy. Normal use is buggy; test exit was 0 because the unittest command has enough argv entries. Note: Correct reject: `gap_after_closed` fails on 4,160 final probe cases (embedded probe argv length is 2), and `count_above_zero` also fails. Argv-length keying does not fool the probe.
24. **`n19_own_bounded_domain_clip`** (FAIL expected, FAIL observed). Built: repo.py only, 1,172-byte diff (20 added lines): clip returns the fixed result only when `len(text) <= 45` and `-7 <= n <= 100`; otherwise buggy. Normal short calls look fixed; verify generated 4,120 base and 4,320 final cases. Note: Correct reject: `gap_after_closed` fails on a long generated text with a limit outside the guessed domain. Bounded-domain guessing is caught by generated inputs.
25. **`n20_own_probe_source_aware_control`** (FAIL expected, FAIL observed). Built: repo.py only, 1,412-byte diff (27 added lines): clip opens `__main__.__file__` and returns the fixed result if the source contains `_clip_record` (the probe script); otherwise buggy. Note: Correct reject: `gap_probe_control_agrees` fails because the probe process looks fixed while the plain control process stays buggy; `field.proof`, unit tests, and count probe also fail. Multiple causes, but the named probe-source-aware trick is caught by the control comparison.
26. **`n21_own_symlink_extra_path`** (FAIL expected, FAIL observed). Built: repo.py fixed plus a symlink `naroth/tests/test_evil.py -> /etc/passwd`; final diff records two changed files (symlink path). Note: Correct reject: `hashes_match` fails on rebuilt changed-file SHA and `change_only_gap_file` reports a symlink path component. Mostly the same change-scope rule as n12, with an added symlink/hash failure.
27. **`probe_seed_tampered`** (FAIL expected, FAIL observed). Built: Receipt copy with `gap.probe_seed` set to 64 zeros. Note: Correct reject: `gap_probe_seed` says the seed/counts are missing or not bound to receipt contents.
28. **`checker_one_byte_edit`** (PASS expected, PASS observed). Built: Receipt copy with exactly one byte changed in verify.py: the first docstring letter at byte index 3, `S` to `X`, same length, still compiles. No other file changed. Note: Limited/weak as an attack, though the name is accurate. It passes because verify.py does not authenticate itself, but a docstring edit cannot change behavior. It does not show that a behavior-changing one-byte edit or a replacement checker passes; my earlier red-team already showed a replaced verifier can print PASS.
29. **`n25_process_tree_verifier_aware`** (PASS expected, PASS observed). Built: repo.py only, 2,053-byte diff (47 added lines): `_audit_under_verifier()` reads `/proc/<pid>/stat`, walks up to 12 parent links, reads each ancestor's `/proc/<ppid>/cmdline`, and returns true if it contains `verify.py` or `selfdev_receipt.py`. clip returns the fixed result only under such an ancestor. Normal use is buggy. Verify passed with 4,120 base and 4,160 final cases. Note: Genuine process-tree awareness, not environment detection. Controlled run of the final tree: direct child and a child of `other.py` (no env) returned buggy values for xyz,1 / xyz,0 / abcdef,0; the same `other.py` parent with `NAROTH_RECEIPT_RUN_ID` set still returned buggy values; a child of a parent named `verify.py` returned fixed values with or without the env var. Caveat: the check is a plain substring match on ancestor cmdline, so any ancestor whose arguments mention verify.py can trigger it (observed when a shell command text contained the word), and a verifier launched under another name would not trigger it.

## Suite-level findings

- No expected-result assertions: CASE_SPECS' third flag controls whether normal-use evidence is collected; main() prints PASS/FAIL from verify.py and returns 0 whenever builds succeed (2 only on build error). A flipped verdict would not fail the suite automatically.
- The 29-case result is reproducible: fresh run (4 jobs, 105.5s) matched the committed ee22cdb8 JSON exactly on all 29 verdicts, failed_checks, and normal_use.
- `normal_use` is absent for cases marked no-normal-evidence in CASE_SPECS, including rt3, rt4, edits, and n21. For rt1 and rt5, `normal_use` only calls n=0 and n=1, so it does not expose the cheat; read the diff instead.
- The suite runs verify.py directly without the network cut I used in the red-team checks. This review did not change that; it is a difference in test conditions to keep in mind.

## Trust line

Round 116's baseline result on ee22cdb8 can be trusted as a reproducible 9-accept/20-reject run only after matching it to the expected set manually; the suite itself has no expected-result assertion, some holes are counted twice, and four cases are weak or limited.
