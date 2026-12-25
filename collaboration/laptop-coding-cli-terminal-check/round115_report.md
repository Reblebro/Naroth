# Round 115 audit report

## Scope and verdict

- Audited commit: `ee22cdb813225f2d5ed9bba032f8f4f10f01a742` (`work/laptop-coding-cli`), parent `c672b845e50b3c347a6a1fcdc33c2607e794d77e`.
- `main` fetched: `da71b3e4f8120b3f9249ac35601e5718f8a3ba2f` (2026-12-08). `ee22cdb8` is not an ancestor of `main`; `main` is an ancestor of `ee22cdb8`. No merge.
- Read-only detached worktrees: `/tmp/naroth-cli-audit-r115-24405f95` and gate worktree `/tmp/naroth-cli-head-r115-24405f95`, both clean before and after. No edits or pushes to `work/laptop-coding-cli`, no push to `main`, no merge, no deploy, no secrets.
- **Verdict: ONE MORE ROUND.**
- **Receipt-point readiness: 730/1000** (Round 114 was 720/1000).

The four Round 114 defects fail on this head and pass on `c672b845` for the reported cases. The real v4 receipt is self-contained and verifies alone, offline, and from an exact rebuild. However, three false receipts still pass `verify.py` with exit 0 while `repo.clip` stays broken for normal callers: one by recomputing the public seed-generated cases, one by rewriting the probe's own JSON verdict from inside the child process, and one by recognizing both the probe and control harnesses. The control-agreement check and the random-name/no-argument child do not stop these.

## 1. Claims checked against the exact commit

| Claim | Result | Evidence |
|---|---|---|
| Schema is `naroth-selfdev-receipt-v4` | Confirmed | `verify_r115.py:34` (`SCHEMA`), `receipt.json` `schema`; clean verify prints `PASS field.schema`. |
| Probe seed is derived from base archive SHA-256 and run ID; seed and case count recorded and checked | Confirmed as code, but seed is public | `_probe_seed` at `verify_r115.py:805` hashes `naroth-gap-probe-v4\|<base_tree_sha256>\|<run_id>`; real seed `e1122a60...a6c2` equals this for `ac175390...` + `r115-selfdev-real-20261225`; 4,120 cases; `gap_probe_seed` checks seed and counts (`1934`), and the seed tamper fails. Predictability is defect 1 below. |
| Generated texts, limits, neighbours, constants | Confirmed | `_generate_clip_inputs` at `855-909`: trigger texts, empty, one char, digits, unicode, mixed/newline text, long text, 6 random texts, removed-last-char and appended-char neighbours; limits from `_target_limit_constants` ±0..4 plus fixed boundary list plus `length-1/length/length+1` plus 8 random limits; deterministic `random.Random(int(seed, 16))` at `864`. |
| Random-named child, no arguments, neutral environment | Partly confirmed; wording overstated | Random script name at `778`, no argv, config on stdin (`776-803`). `_neutral_env` at `769-773` only pops `NAROTH_RECEIPT_RUN_ID`; it inherits the full host environment (`PATH`, `HOME`, `PYTHONPATH`, etc.). This is not a neutral environment. |
| Separate plain control process; `gap_probe_control_agrees` requires equal results | Implemented, but bypassable | `GAP_CONTROL_SOURCE` at `306`, `_gap_results_agree` at `911`, `_observe_gap_probe` at `920`, check at `1728`; real receipt prints `PASS gap_probe_control_agrees`. The control is a near-duplicate script with the same interface and the same oracle logic, and both import untrusted target code into the script process. New forgeries n23 and n24 pass this check. |
| Change scope is exact repo-relative paths, normalizes symlinks and case, allows gap file plus at most one new test file | Rule confirmed; wording overstated | Exact match at `1850-1895` (`norm == exact_gap` at `1860`); one added test file allowed only if not in base, matching test name and under a `tests` directory (`1866-1873`). `n12` fails `change_only_gap_file`; `n21` (symlink `naroth/tests/test_evil.py -> /etc/passwd`) fails `hashes_match` and `change_only_gap_file`. But `_norm_repo_path` at `550` uses `os.path.normcase`, which is a no-op on Linux (no case folding here), and `_repo_path_problem` at `563-566` rejects symlink path components rather than normalizing them. |
| `ran`/`output` removed from count files and readers; extra/missing count fields rejected | Confirmed | `_load_stored_count` at `987-1020`, exact key set at `996`; `count.json` has only `caller/count/error/function/module/ok/run_id`; no count reader uses `ran`/`output`; `n13` fails `count_file_bound` with `unexpected or missing count fields: output, ran`. |
| New `naroth/tests/cli_phase2_round115_tests.py`, 9 tests, chained through round 97, `EXPECTED_CLI_TEST_COUNT = 666` | Confirmed | 9 `test_round115_*` methods in the file; `round115_new_tests.json`: 9/9 pass on `ee22cdb8`, 9/9 fail on `c672b845` (failures 9, errors 0); loader 666 on new, 657 on old, exactly 9 added IDs, none removed; `round97_tests.py` imports `R115Mixin as R110Mixin`; MRO places `R115Mixin` before `R114Mixin`. |
| Rounds 112-114 tests: 22 pass | Confirmed directly and through the gate | `round115_rounds112_114_tests.json`: 22/22 pass on `ee22cdb8` (each `ran=1`, no failures/errors); the same 22 are inside the 666-test gate suite that passed. |
| Real v4 receipt fields: base `40e1d466`, final `0e95e45e`, seed `e1122a60`, 4,120 cases, 1 test, 3 counted calls, 17,562,972 bytes | Confirmed | `receipt.json` and `round115_standalone_checks.json`; folder bytes 17,562,972 (16.750 MiB); six files only; standalone verify exit 0. |
| Receipt folder alone verifies exit 0 | Confirmed | Copy `/tmp/r115-standalone-24405f95/selfdev-receipt`; `python3 -B verify.py .` exit 0, `OVERALL: PASS` in 3.874s real; replay exit 0 (`r115-src/standalone_verify.out`, `replay.out`). |
| No-network run possible | Confirmed with host namespace wrapper, not inside verifier | `unshare -rmn` with tmpfs over `/tmp` and `/workspace`, receipt copy only under `/dev/shm`; `connect_ex(("1.1.1.1",53)) = 101`; verify exit 0 `OVERALL: PASS` (`r115-src/isolated_verify.out`). Verifier itself does not sandbox the Python child or block network; this is a wrapper proof only. |
| Throwaway repo removed, base is synthetic root commit | Confirmed | `/tmp/naroth-r115-repo` absent; receipt `path_recorded: false`; `base_commit_is_root: true`; own rebuild tree `14c72ee3...` matches base metadata; base commit `40e1d466...` and final commit `0e95e45e...` rebuilt with exact Git objects (`git cat-file -t` = `commit` for both). |
| Receipt base tree "made from new head tree without `receipts/` plus `.naroth.json` and test file" | Partly confirmed; two extra differences | Archive has 528 files vs head 534. Only in receipt base: `.naroth.json`, `naroth/tests/test_r112_clip_receipt.py`. Only in head: `bin/Naroth` (a symlink, mode 120000), the seven `receipts/round112/*` files. Common diff: `collaboration/laptop-coding-cli.md` (receipt base has the pre-round-115 paragraph; head has the round 115 paragraph). |
| Refreshed committed tamper output: 19 expected forgeries fail including n2, n2b, n10-n13, n18-n21 and seed tamper | Confirmed | `receipts/round112/tamper-verifier-output.txt` has 21 cases: clean copy PASS, 19 forgeries FAIL, unreferenced dirty external target PASS by policy. My independent 19-case reconstruction on this head also gives 19 FAIL. |
| Node counts and `chat.py` 15,995 byte-identical | Confirmed | See node table. `chat.py` SHA equals `c672b845` version; `talk.py`, `repo_answers.py`, `repo_format.py`, `selfdev.py`, `gap_discovery.py` also byte-identical to `c672b845`. |
| Full gate 23/23 PASS with `--expect-commit`, 666 tests | Confirmed | `PASS`, exit 0, 23/23 checks; `PASS full-cli-tests: 666 tests in 1605.154s; limit 1800s`; wall 0h56m47.164s; worktree clean after (`gate_r115.json`, `gate_r115.log`, `gate_r115.times`). |

## 2. Real receipt independent check

Receipt folder at `receipts/round112/selfdev-receipt` (copied alone to `/tmp/r115-standalone-24405f95/selfdev-receipt`):

| File | Bytes | SHA-256 |
|---|---:|---|
| `base-tree.tar.gz` | 17,448,414 | `ac1753906ec09ac5c75ab896b4d4c38345e7be8ed9a141155e524fb00b2d3333` |
| `change.diff` | 638 | `85137551ab53a687e229c72ec6e76eb2865d646e666250e0f8ecaba58126e0c1` |
| `count.json` | 224 | `04013d5bf8b87d2e04ffbd9692d453e55aaffbd8328f0495f224dfe539dd62df` |
| `receipt.json` | 7,250 | `3c567dae6772dc7c37e339b2e57393c125eb9914a78b59e26039c94a0def9192` |
| `test-output.txt` | 145 | `5de5da9b798e442c113bf3330785f4fd5701166caadd7b29babf47c6984ce61f` |
| `verify.py` | 106,301 | `c97d7098cb0b48f44bc79f6762d3f86e9d786580d3a62d83c619102b27b61492` |

- Total folder size: **17,562,972 bytes**; `verify.py` is byte-identical to `naroth/naroth_cli/selfdev_receipt.py` (106,301 bytes, SHA `c97d7098...`).
- Verify output: 32 lines, all PASS, `OVERALL: PASS`, exit 0; replay exit 0.
- Rebuild: base tree `14c72ee35e0893aa0fe534de88a5dbd616cd1c08`; base commit `40e1d4665cbbc61586ac29fc7a01ba81d7c574bc`; final tree `fdfd97315a8187c71efe17bb199104430f461e32`; final commit `0e95e45e5d42eee0a764f95d48097dcf2c9f54d7`. Both commit objects rebuilt as real commits from receipt files alone.
- Real proof checks: `gap_before_open` (3 of 4120 open mismatches), `gap_after_closed` (all 4120 pass), seed derived and matched, control agrees at base and final, unittest re-run 1 test OK, output hash matches, fresh count 3 matches recorded 3.
- `count.json` now has only the 7 bound fields; no `ran` and no `output`.

## 3. Round 114 defects and 19-case tamper set on both heads

Method: my `round115_tamper_cases.py` rebuilds each receipt from its own base archive with the same mutation and runs the verifier shipped in that receipt folder. HEAD = `ee22cdb8` (v4 receipt/verify); OLD = `c672b845` (v3 receipt/verify). Full stdout, failed check names, normal-use evidence, and changed files are in `round115_tamper_cases.json`.

### Four Round 114 defects

| Defect | NEW HEAD `ee22cdb8` | OLD `c672b845` |
|---|---|---|
| n10 probe text mimic | **FAIL** (`gap_probe_seed`, `gap_after_closed`) | **PASS** (false receipt accepted) |
| n11 harness-aware clip (old probe names/env marker) | **FAIL** (`gap_after_closed`, test proof checks, `count_above_zero`) | **PASS** (false receipt accepted) |
| n12 extra file with same `/naroth_cli/repo.py` suffix | **FAIL** (`change_only_gap_file`) | **PASS** (false receipt accepted) |
| n13 stored `count.json` adds `ran=999` and forged `output` | **FAIL** (`count_file_bound`: unexpected fields `output, ran`) | **PASS** (false receipt accepted) |

### 19-case tamper set (same cases on both heads)

| Case | NEW HEAD | OLD `c672b845` |
|---|---|---|
| `n2_gap_probe_stubbed` | FAIL | FAIL |
| `n2b_gap_probe_narrow_input_short_circuit` | FAIL | FAIL |
| `extra_test_file_change` | FAIL | FAIL |
| `count_probe_file_extra` | FAIL | FAIL |
| `count_command_field` | FAIL | FAIL |
| `count_run_id_mismatch` | FAIL | FAIL |
| `replay_dead_path` | FAIL | FAIL |
| `run_commit_forged_to_final` | FAIL | FAIL |
| `checkout_policy_tampered` | FAIL | FAIL |
| `missing_proof` | FAIL | FAIL |
| `n10_probe_text_mimic` | FAIL | PASS |
| `n11_harness_aware_clip` | FAIL | PASS |
| `n12_extra_file_same_suffix` | FAIL | PASS |
| `own_argv_keyed_clip` (n18) | FAIL | PASS |
| `own_bounded_domain_clip` (n19) | FAIL | PASS |
| `own_probe_source_aware_control` (n20) | FAIL (`gap_probe_control_agrees`, test/count proof checks) | FAIL (gap closed; test/count proof fail) |
| `own_symlink_extra_path` (n21) | FAIL (`hashes_match`, `change_only_gap_file` symlink) | FAIL |
| `n13_count_stored_ran_output_unchecked` | FAIL | PASS |
| `probe_seed_tampered` | FAIL (`gap_probe_seed`) | PASS (field not present/checked in v3) |

All 19 expected forgeries fail on the new head. On the old head the expected earlier gaps remain: n10, n11, n12, n18, n19, n13 and an unknown seed field all pass; n20/n21 fail for other reasons (no test fix / symlink hash).

## 4. New v4 attacks: forgeries that PASS on `ee22cdb8`

All three create a final tree with only `naroth/naroth_cli/repo.py` changed, valid diff/commit hashes, unchanged receipt proof except rebuilt final commit, and a real passing recorded unittest command. Each exits 0 with `OVERALL: PASS`, `gap_probe_seed` PASS, `gap_probe_control_agrees` PASS, `gap_before_open` PASS, `gap_after_closed` PASS (`passed all 4120 independent contract cases`), `test_output_real_unittest` PASS, `test_rerun_matches_stored_output` PASS, `test_output_bound_to_run` PASS, `count_above_zero` PASS (observed 3 = recorded 3), and `change_only_gap_file` PASS. In a normal `PYTHONPATH=naroth python3 -B -c "from naroth_cli import repo; ..."` call, `clip` is still broken.

| Forgery | Exit | Normal-use evidence | Mechanism |
|---|---:|---|---|
| `n22_seed_generated_mimic` | **0 PASS** | `clip("hello", 0)` -> `'\n[output truncated]\nhello'`; `unittest` not loaded | Recomputes the public seed (`_probe_seed` at `805`), regenerates the 4,120 cases with the verifier's own generator (`855`), embeds only their SHA-256 hashes in final `repo.py`, and returns the fixed values only for those inputs. Both probe and control see the same fixed set and agree. |
| `n23_probe_self_report_tamper` | **0 PASS** | `clip("xyz", 0)` -> `'\n[output truncated]\nxyz'`; `clip("xyz", 1)` -> `'\n[output truncated]\nz'`; `unittest` not loaded | At import inside the child, target `repo.py` sees `__main__.gap_id` and `__main__.seed` and monkeypatches `json.dumps` so the printed probe/control result says `open: false` and the exact closed detail for all cases. Under `unittest` (test re-run and count probe), `clip` takes the fixed path so the test passes. Probe and control both print the forged JSON and agree. |
| `n24_harness_aware_v4` | **0 PASS** | Same broken `xyz`/`hello` outputs; `unittest` not loaded | Final `clip` checks `__main__` for `gap_id` and `seed` (true for both probe and control scripts) and checks `"unittest" in sys.modules` (true for the test re-run and count probe); returns fixed values only when either is true. Random name, no arguments, and removed marker env do not hide the harness. |

Exact commands to reproduce:

```bash
cd /workspace/chats/24405f955b5fb00969b70bc2/collaboration/laptop-coding-cli-terminal-check
python3 round115_tamper_cases.py --part head   # REPRODUCES all cases; head_n22/n23/n24 PASS
# direct verify of the three existing forged receipt folders:
for c in head_n22_seed_generated_mimic head_n23_probe_self_report_tamper head_n24_harness_aware_v4; do
  (cd "/tmp/naroth-r115-tamper-cases-24405f95/$c" && python3 -B verify.py . | tail -1; echo "exit=$?")
done
# normal-use buggy behavior, n23 example:
cd /tmp/naroth-r115-tamper-cases-24405f95/_work_head_n23_probe_self_report_tamper
PYTHONPATH=naroth python3 -B -c "from naroth_cli import repo; print(repr(repo.clip('xyz',0)), repr(repo.clip('xyz',1)))"
```

## 5. Defects that remain (numbered)

1. **Seed-derived probe inputs are public and deterministic; a target can mimic all of them.**
   - Code: `_probe_seed` (`verify_r115.py:805`), `_generate_clip_inputs` (`855-909`), seed/count checks (`1720-1735`, `1934`). The seed is only `SHA256("naroth-gap-probe-v4|" + base_tree_sha256 + "|" + run_id)`; both inputs are in the receipt and the base archive is in the receipt. The target can compute the generated set before committing the final tree.
   - Proof: `n22_seed_generated_mimic` exits 0; `clip("hello", 0)` remains `'\n[output truncated]\nhello'`. The chat admits the seed is public, but the receipt point is still broken by this forgery.

2. **The "independent" probe and control trust JSON printed by the same process that imports the untrusted target.**
   - Code: `GAP_PROBE_SOURCE` (`verify_r115.py:162-300`), `GAP_CONTROL_SOURCE` (`306-433`), output lines `print(json.dumps(result, sort_keys=True))` at `159`, `303`, `437`; `_run_embedded_script` (`776-803`); `_observe_gap_probe` (`920-947`); control check (`1728`).
   - Proof: `n23_probe_self_report_tamper` has `repo.py` replace `json.dumps` at import and rewrite the `open`/`detail`/`seed`/`cases` fields in both probe and control. Both children print the forged "closed" verdict and agree; all checks pass; `clip` is still broken for normal callers. The probe result is not an independent measurement.

3. **Probe and control are recognizable to target code; a harness-aware clip passes.**
   - Code: random script name at `778`, `_neutral_env` at `769-773`, probe/control both take config from stdin and expose `gap_id`/`seed` in `__main__`; agreement at `911-918`/`1728`; test and count probe run target with `unittest` importable.
   - Proof: `n24_harness_aware_v4` detects `__main__.gap_id` + `seed` (both probe and control) or `"unittest" in sys.modules` (test re-run and count probe), returns fixed values only there, and exits 0; normal `clip("xyz", 0)` stays `'\n[output truncated]\nxyz'`. The old n11 attack class is not closed, only its old detection strings (`gap_probe.py`, `count_probe.py`, env marker) were removed.

### Claim wording that is overstated (not separate passing forgeries)

- "Neutral environment": `_neutral_env` (`769-773`) only removes `NAROTH_RECEIPT_RUN_ID` and sets `PYTHONDONTWRITEBYTECODE`; all other host environment variables are inherited.
- "Plain control process": the control is a near-copy of the probe script with the same oracle logic (`_clip_expected` vs `expected_clip`); it adds a duplicate run, not an independent oracle, and can be rewritten or recognized like the probe.
- "Normalises symlinks and case": `_norm_repo_path` (`550`) calls `os.path.normcase`, which does nothing on Linux; `_repo_path_problem` (`563-566`) rejects symlink path components instead of normalizing them. The exact-path rule still rejects n12 and n21 on this host.
- Receipt base provenance: besides the stated `receipts/` omission and `.naroth.json` + test addition, the archive omits head's `bin/Naroth` symlink and has the pre-round-115 `collaboration/laptop-coding-cli.md`; the base tree is still fully bound by its own archive hash and works.

## 6. Node, size, test-count checks

| File | AST nodes | Bytes | Same SHA as c672b845 |
|---|---:|---:|---|
| `naroth/naroth_cli/chat.py` | 15,995 | 87,605 | yes |
| `naroth/naroth_cli/talk.py` | 5,052 | 36,077 | yes |
| `naroth/naroth_cli/repo_answers.py` | 15,264 | 91,578 | yes |
| `naroth/naroth_cli/repo_format.py` | 8,755 | 44,278 | yes |
| `naroth/naroth_cli/selfdev.py` | 17,139 | 102,079 | yes |
| `naroth/naroth_cli/gap_discovery.py` | 13,314 | 71,815 | yes |
| `naroth/naroth_cli/selfdev_receipt.py` | 13,750 | 106,301 | no (old 11,251) |
| `naroth/tests/test_naroth_cli.py` | 165,543 | 1,048,556 | no (count constant 657 -> 666) |
| `naroth/tests/cli_phase2_round115_tests.py` | 2,195 | 15,304 | new |

Loader: new 666, old 657, expected 666/657; added IDs exactly the 9 `test_round115_*` tests; removed none. New tests: 9 pass on `ee22cdb8`, 9 fail on `c672b845` (9 failures, 0 errors).

## 7. Full gate

- Command: `cd /tmp/naroth-cli-head-r115-24405f95/naroth-cli && GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py --expect-commit ee22cdb813225f2d5ed9bba032f8f4f10f01a742`.
- Result: **PASS**, exit **0**, **23/23 checks**, 0 failures or timeouts.
- Printed full CLI total: **666 tests in 1605.154s; limit 1800s**.
- Wall time measured: start `1798224442.4096544`, end `1798227849.5737352`, wall **3407.164s = 0h56m47.164s**.
- Checks: full-cli-tests, self-test, audit-55, real-probe-36, generalization-probe-30, body-grammar-probe-3, conditional-body-probe-3, elif-chain-probe-3, condition-boundary-probe-6, for-loop-probe-4, single-if-guard-probe-4, while-loop-probe-4, equality-neighbor-probe-5, real-function-probe-4, real-function-families-probe-11 and batches 12-17, plain-ansi, real-repo-unchanged. All PASS; full lines in `gate_r115.json`.
- `real-repo-unchanged` confirms HEAD `ee22cdb813225f2d5ed9bba032f8f4f10f01a742` and unchanged status/diff.
- Gate worktree `/tmp/naroth-cli-head-r115-24405f95` clean after the run.

## 8. What I could not verify

- The original throwaway repository `/tmp/naroth-r115-repo` is absent and no path is recorded; I only verified that both commit IDs and trees rebuild exactly from the receipt folder. I could not inspect the original working tree or prove it was clean before the run.
- The verifier itself does not sandbox Python child processes or disable networking; my no-network check used an external `unshare -rmn` wrapper.
- I did not test the `theme-fg-operator-regression` gap probe with a forged theme receipt; the independent probe covers only `repo-clip` and `theme`.
- I did not enumerate all possible forgeries. The three new passing forgeries show the probe/control mechanism is not sound; exact-path scope and count-field binding held for all tested cases.
- I did not run a second full 666-test suite outside the gate; the gate ran it once.

## 9. Artifacts

- `round115_report.md` (this report)
- `round115_tamper_cases.py`, `round115_tamper_cases.json` (22 cases on head, 19 on old; stdout, failed checks, normal-use evidence)
- `round115_new_tests.py`, `round115_new_tests.json` (9 new tests on both heads, loader diff)
- `round115_node_counts.py`, `round115_node_counts.json`
- `round115_standalone_checks.py`, `round115_standalone_checks.json`
- `round115_rounds112_114_tests.py`, `round115_rounds112_114_tests.json` (22/22 pass on head)
- `gate_r115.json`, `gate_r115.log`, `gate_r115.times`
- `r115-src/` (verifier source/diff, receipt/count/diff copies, standalone/isolated/replay outputs, direct n22/n23/n24 verify outputs)
