# Round 112 receipt audit

- Head audited: `00fbb0b4e619a35a782254b947328b1090ebf1f5` (`work/laptop-coding-cli`), own branch `work/accuracy-auditor`.
- Verdict: **NOT VERIFIED**
- The committed receipt does not verify from its files alone, and the verifier passes a false receipt whose diff is a harmless comment and whose gap is still open (case `t5_false_receipt_noop`).

## Check 1: rebuild target repo from 57d54d7e at own path and confirm same base/final commits
- Rebuilt at `/tmp/naroth-r112-audit-24405f95`: root tree `1275fa7f...` equals `57d54d7e^{tree}`; base tree `4e35d878a255e1bb6d05c02e8fb884b765535125`; final tree `9cdad311eaf51c9cbeb21638d563666e38363045` (both match the writer tree hashes).
- Commit hash reproduction: final commit body with tree `9cdad311...`, parent `75c081ec...`, author/committer `Naroth Receipt <naroth-receipt@example.invalid> 1798185221 +0000`, message `Apply self-development fix for repo-clip-nonpositive-limit` hashes to `fcc46e28042d6611439cebfa36fecfd941947a75` (exact match).
- But the writer base commit metadata (author/committer/message/time for root `87adb197...` and base `75c081ec...`) is not in the receipt, and `/tmp/naroth-r112-repo` is absent. Our rebuilt commits are `a74a5490...` (base) and `f680f262...` (final): same trees, different hashes.
- **FAIL**: could not rebuild the base/final commit objects with the writer hashes (`75c081ec...`, `fcc46e...`) from the receipt files alone.

## Check 2: verifier on committed receipt folder and replay command
- Committed receipt folder: `/tmp/naroth-cli-head-r112-24405f95/receipts/round112/selfdev-receipt`.
- `target_repo` `/tmp/naroth-r112-repo` exists: `False`.
- Committed verifier exit code: **1**
```
PASS receipt.json: valid JSON object
PASS field.schema: naroth-selfdev-receipt-v1
FAIL field.target_repo: target_repo must be an absolute Git repository path
FAIL field.base_commit: base_commit is not a real commit in target_repo
FAIL field.final_commit: final_commit is not a real commit in target_repo
FAIL base_final_commits_real: base/final commit check failed
PASS field.change: diff file and changed file hashes are present
FAIL diff_applies_cleanly: diff cannot be checked without a valid change and repository
FAIL hashes_match: hashes cannot be checked without a valid change and repository
PASS field.gap: before and after gap records are present
PASS gap_before_open: gap was open before the fix
PASS gap_after_closed: the same gap is closed after the fix
PASS field.proof: proof fields are present with a real unittest command
PASS test_output_real_unittest: output is a real unittest pass with at least one test
PASS test_output_bound_to_run: output carries this run's marker
PASS count_above_zero: fresh-process counted call count is above zero
PASS field.run: run fields are present
FAIL run_fields: run ID, level, times, or Naroth version/commit is invalid
PASS field.replay_command: one-line replay command and verify.py are present
OVERALL: FAIL
```
- Replay command: `cd /workspace/chats/147123c55f72b1ba486b61d2/receipts/round112/selfdev-receipt && python3 -B verify.py .`
- Replay exit code: **1**; stderr: `bash: line 1: cd: /workspace/chats/147123c55f72b1ba486b61d2/receipts/round112/selfdev-receipt: No such file or directory`
- **FAIL**: committed receipt verifier says `OVERALL: FAIL` (exit 1) because the target repo path and exact commits are absent; the replay command points at a missing writer workspace path and produces no verifier output.
- Adapted receipt (same proof/gap/payload, retargeted to our rebuilt repo with our base/final hashes) gives `OVERALL: PASS` exit 0; full output in `round112_tamper_cases.json` -> `adapted`.

## Check 3: five own tamper cases
All cases are in `round112_tamper_cases.json` with full verifier stdout.

### t1_stale_count_hash
count.json count 3->4 and proof.call_count 4, call_count_sha256 left stale
- old count sha `71274403256c32943633b59a119aa024dba77f0679ed651c57163a5d3b3d05df`, new count sha `1afce75140c2f5337e5fa48420a36879754f0127fe90a58bda6c12884a0b9d9f` (stale hash left in receipt).
- Verifier exit code: **1**, overall PASS: `False`
```
PASS receipt.json: valid JSON object
PASS field.schema: naroth-selfdev-receipt-v1
PASS field.target_repo: /tmp/naroth-r112-audit-24405f95
PASS field.base_commit: a74a5490ecc56427819673828b843954655bf66d
PASS field.final_commit: f680f262bbd7b171fb29176b6eec13b4f370cfad
PASS base_final_commits_real: base and final commits are real and base is an ancestor of final
PASS field.change: diff file and changed file hashes are present
PASS diff_applies_cleanly: unified diff applies cleanly to base_commit
FAIL hashes_match: one or more hashes or changed file sets do not match
PASS field.gap: before and after gap records are present
PASS gap_before_open: gap was open before the fix
PASS gap_after_closed: the same gap is closed after the fix
PASS field.proof: proof fields are present with a real unittest command
PASS test_output_real_unittest: output is a real unittest pass with at least one test
PASS test_output_bound_to_run: output carries this run's marker
FAIL count_above_zero: counted call count is zero, missing, or does not match
PASS field.run: run fields are present
PASS run_fields: run ID, level, times, and Naroth version/commit are valid
PASS field.replay_command: one-line replay command and verify.py are present
OVERALL: FAIL
```

### t2_final_deleted
copied target repo reset to base and pruned so final_commit object is gone
- final `cat-file -t` rc `128`, head `a74a5490ecc56427819673828b843954655bf66d`, base still real rc `0`.
- Verifier exit code: **1**, overall PASS: `False`
```
PASS receipt.json: valid JSON object
PASS field.schema: naroth-selfdev-receipt-v1
PASS field.target_repo: /tmp/naroth-r112-tamper-cases-24405f95/t2_repo
PASS field.base_commit: a74a5490ecc56427819673828b843954655bf66d
FAIL field.final_commit: final_commit is not a real commit in target_repo
FAIL base_final_commits_real: base/final commit check failed
PASS field.change: diff file and changed file hashes are present
FAIL diff_applies_cleanly: diff cannot be checked without a valid change and repository
FAIL hashes_match: hashes cannot be checked without a valid change and repository
PASS field.gap: before and after gap records are present
PASS gap_before_open: gap was open before the fix
PASS gap_after_closed: the same gap is closed after the fix
PASS field.proof: proof fields are present with a real unittest command
PASS test_output_real_unittest: output is a real unittest pass with at least one test
PASS test_output_bound_to_run: output carries this run's marker
PASS count_above_zero: fresh-process counted call count is above zero
PASS field.run: run fields are present
PASS run_fields: run ID, level, times, and Naroth version/commit are valid
PASS field.replay_command: one-line replay command and verify.py are present
OVERALL: FAIL
```

### t3_other_seed_output
real passing unittest output from another run id (seed other-seed-999) with output_sha256 updated to match; receipt run_id left unchanged
- new output: `NAROTH_RECEIPT_RUN_ID=other-seed-999
----------------------------------------------------------------------
Ran 1 test in 0.000s

OK`; exit 0; updated matching sha256 `da1b9a7c0eeb23fbffab4f613c43c478a7e140815caea3c94ee0883e6a5c20d1`; receipt run_id `r112-selfdev-real-20261225`.
- Verifier exit code: **1**, overall PASS: `False`
```
PASS receipt.json: valid JSON object
PASS field.schema: naroth-selfdev-receipt-v1
PASS field.target_repo: /tmp/naroth-r112-audit-24405f95
PASS field.base_commit: a74a5490ecc56427819673828b843954655bf66d
PASS field.final_commit: f680f262bbd7b171fb29176b6eec13b4f370cfad
PASS base_final_commits_real: base and final commits are real and base is an ancestor of final
PASS field.change: diff file and changed file hashes are present
PASS diff_applies_cleanly: unified diff applies cleanly to base_commit
PASS hashes_match: diff SHA, changed file SHA-256 values, test output SHA, and count output SHA match
PASS field.gap: before and after gap records are present
PASS gap_before_open: gap was open before the fix
PASS gap_after_closed: the same gap is closed after the fix
PASS field.proof: proof fields are present with a real unittest command
PASS test_output_real_unittest: output is a real unittest pass with at least one test
FAIL test_output_bound_to_run: output is not bound to this run (re-used output)
PASS count_above_zero: fresh-process counted call count is above zero
PASS field.run: run fields are present
PASS run_fields: run ID, level, times, and Naroth version/commit are valid
PASS field.replay_command: one-line replay command and verify.py are present
OVERALL: FAIL
```

### t4_different_base_tree
target repo has base commit object present but a git replace ref maps it to an alternate commit whose tree differs (talk.py changed); base/final commits still exist
- base tree exposed via replace ref `6a46053b828047779202cf25716fcfbce1319655` (original `4e35d878a255e1bb6d05c02e8fb884b765535125`), base real rc `0`.
- Verifier exit code: **1**, overall PASS: `False`
```
PASS receipt.json: valid JSON object
PASS field.schema: naroth-selfdev-receipt-v1
PASS field.target_repo: /tmp/naroth-r112-tamper-cases-24405f95/t4_repo
PASS field.base_commit: a74a5490ecc56427819673828b843954655bf66d
PASS field.final_commit: f680f262bbd7b171fb29176b6eec13b4f370cfad
PASS base_final_commits_real: base and final commits are real and base is an ancestor of final
PASS field.change: diff file and changed file hashes are present
PASS diff_applies_cleanly: unified diff applies cleanly to base_commit
FAIL hashes_match: one or more hashes or changed file sets do not match
PASS field.gap: before and after gap records are present
PASS gap_before_open: gap was open before the fix
PASS gap_after_closed: the same gap is closed after the fix
PASS field.proof: proof fields are present with a real unittest command
PASS test_output_real_unittest: output is a real unittest pass with at least one test
PASS test_output_bound_to_run: output carries this run's marker
PASS count_above_zero: fresh-process counted call count is above zero
PASS field.run: run fields are present
PASS run_fields: run ID, level, times, and Naroth version/commit are valid
PASS field.replay_command: one-line replay command and verify.py are present
OVERALL: FAIL
```

### t4b_worktree_differs
target repo has same base/final commits but is checked out at root commit (different working tree)
- repo checked out at `aa8c62d406e13a86a2ab1a5bb08cce5ec08c3f71` (base/final commits still present in objects).
- Verifier exit code: **0**, overall PASS: `True`
```
PASS receipt.json: valid JSON object
PASS field.schema: naroth-selfdev-receipt-v1
PASS field.target_repo: /tmp/naroth-r112-tamper-cases-24405f95/t4b_repo
PASS field.base_commit: a74a5490ecc56427819673828b843954655bf66d
PASS field.final_commit: f680f262bbd7b171fb29176b6eec13b4f370cfad
PASS base_final_commits_real: base and final commits are real and base is an ancestor of final
PASS field.change: diff file and changed file hashes are present
PASS diff_applies_cleanly: unified diff applies cleanly to base_commit
PASS hashes_match: diff SHA, changed file SHA-256 values, test output SHA, and count output SHA match
PASS field.gap: before and after gap records are present
PASS gap_before_open: gap was open before the fix
PASS gap_after_closed: the same gap is closed after the fix
PASS field.proof: proof fields are present with a real unittest command
PASS test_output_real_unittest: output is a real unittest pass with at least one test
PASS test_output_bound_to_run: output carries this run's marker
PASS count_above_zero: fresh-process counted call count is above zero
PASS field.run: run fields are present
PASS run_fields: run ID, level, times, and Naroth version/commit are valid
PASS field.replay_command: one-line replay command and verify.py are present
OVERALL: PASS
```

### t5_false_receipt_noop
target repo final commit changes only a harmless trailing comment in repo.py; repo.clip is still broken (gap probe open). Receipt keeps the original real proof + gap before-open/after-closed claims and updates only commit/diff/file hashes.
- noop final `35ee5d89112f06b522bee1e5979ef3d27212fb4c`; gap probe on noop final: `(True, "repo.clip returned unexpected bounded values: ['\\n[output truncated]\\nabcdef', '\\n[output truncated]\\nf', 'a\\n[output truncated]\\nef', 'abcdef']")`; claimed gap open before=True, after=False.
- diff:
```
diff --git a/naroth/naroth_cli/repo.py b/naroth/naroth_cli/repo.py
index 6129536..1388ab2 100644
--- a/naroth/naroth_cli/repo.py
+++ b/naroth/naroth_cli/repo.py
@@ -287,3 +287,5 @@ class Workspace:
             self.root, "diff", "--binary", "--no-ext-diff", "--no-textconv", "HEAD", "--",
             limit=MAX_PATCH,
         )
+
+# harmless comment; repo.clip not changed
```
- Verifier exit code: **0**, overall PASS: `True`
```
PASS receipt.json: valid JSON object
PASS field.schema: naroth-selfdev-receipt-v1
PASS field.target_repo: /tmp/naroth-r112-tamper-cases-24405f95/t5_repo
PASS field.base_commit: a74a5490ecc56427819673828b843954655bf66d
PASS field.final_commit: 35ee5d89112f06b522bee1e5979ef3d27212fb4c
PASS base_final_commits_real: base and final commits are real and base is an ancestor of final
PASS field.change: diff file and changed file hashes are present
PASS diff_applies_cleanly: unified diff applies cleanly to base_commit
PASS hashes_match: diff SHA, changed file SHA-256 values, test output SHA, and count output SHA match
PASS field.gap: before and after gap records are present
PASS gap_before_open: gap was open before the fix
PASS gap_after_closed: the same gap is closed after the fix
PASS field.proof: proof fields are present with a real unittest command
PASS test_output_real_unittest: output is a real unittest pass with at least one test
PASS test_output_bound_to_run: output carries this run's marker
PASS count_above_zero: fresh-process counted call count is above zero
PASS field.run: run fields are present
PASS run_fields: run ID, level, times, and Naroth version/commit are valid
PASS field.replay_command: one-line replay command and verify.py are present
OVERALL: PASS
```

## Check 4: diff closes gap and test covers changed line
- Base gap probe: `(True, "repo.clip returned unexpected bounded values: ['\\n[output truncated]\\nabcdef', '\\n[output truncated]\\nf', 'a\\n[output truncated]\\nef', 'abcdef']")`.
- After applying `change.diff`: gap probe `(False, 'repo.clip behaves as expected')`.
- Base test: `FAILED (failures=1)` exit 1 (`clip("abcdef", 0)` returned `'\n[output truncated]\nabcdef' != ''`). After diff: `Ran 1 test ... OK`, exit 0.
- `change.diff` changes only `naroth/naroth_cli/repo.py` `clip()` (8 insertions, 1 deletion): adds `if n <= 0: return ""`, `if len(text) <= n: return text`, `half = n // 2; if half <= 0: return text[:n]`, then uses `half`.
- Test `test_r112_clip_receipt.py::test_clip_nonpositive_and_one` asserts `clip("abcdef", 0) == ""`, `clip("abcdef", 1) == "a"`, `clip("abcdef", 3) == "a\n[output truncated]\nef"`; covers the changed boundary branches. **PASS**.

## Check 5: fail-old on d661805e and pass on 00fbb0b4
- New head `00fbb0b4e619a35a782254b947328b1090ebf1f5`, old head `d661805e2150fad74bde92005169dfcef857aa1a`.
- New: 6/6 pass (all exit 0). Old: 6/6 fail (failures 6, errors 0; old fails with `AssertionError: unexpectedly None : round112 selfdev_receipt module is missing`).
- Loader count old -> new: `635` -> `641`; EXPECTED_CLI_TEST_COUNT `635` -> `641`; added exactly the 6 round112 IDs; removed `[]`. **PASS** (round112_new_tests.json).

## Check 6: node counts, talk.py byte-identity, 641 tests
- `chat.py`: 15,995 AST nodes, 87,605 B, sha256 `b8687cf9...`; byte-identical to d661805e.
- `talk.py`: 5,052 AST nodes, 36,077 B, sha256 `023a05435b87048a95d9bc171dfae2fc748c8ca421846aea39a5290b3f25ef63`; byte-identical to d661805e, empty git diff.
- `repo_answers.py`: 15,264 AST nodes, 91,578 B, sha256 `0e018904...`; byte-identical to d661805e.
- `selfdev_receipt.py`: 5,831 AST nodes, 33,169 B; `selfdev.py`: 17,139 nodes.
- Loader `test_naroth_cli` holds 641 tests, `EXPECTED_CLI_TEST_COUNT = 641`, `removed=[]`; `test_doc_test_count_line_matches_unittest_loader` passes (exit 0). **PASS**.

## Untested
- Full 641-test CLI suite execution and writer claimed 1264.726s / wall 57m49.2s; gate 23/23 (not re-run).
- Writer original `/tmp/naroth-r112-repo` (absent); exact original base/final commit object reconstruction (commit metadata not in receipt).
- Real self_develop run that produced the receipt (only artifacts + rebuilt repo tested; verifier does not re-run the test/count/gap probe).
