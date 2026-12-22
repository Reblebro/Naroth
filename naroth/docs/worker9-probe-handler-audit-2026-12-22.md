# Worker 9 probe-handler close audit (2026-12-22)

Branch audited: `work/selfdev-champ` at
`b00dadf762cfb072beda16544d40d9ea12051ed3` (`b00dadf7`, audit-doc commit).
Nine fixes: `9ac2c157c349a82d3263895c2a5babd2e51f8bfa` (`9ac2c157`).
Parent: `c52e2f80e253d3fa611bd252addafe9f23509b33` (`c52e2f80`).

Hashes were confirmed before judging: `FETCH_HEAD` and the detached worktree at
`/tmp/r9/target` both gave `b00dadf762cfb072beda16544d40d9ea12051ed3`;
`9ac2c157^` gave `c52e2f80...`; `git merge-base --is-ancestor 9ac2c157 HEAD`
returned 0. A second detached worktree at `/tmp/r9/target_parent` held
`c52e2f80` for parent comparison.

Holdout: `audit_holdouts/selfdev_probe_handler_audit_holdout.py`. The file was
written before reading target source, using only the Worker 9 report, the target
audit doc `naroth/docs/probe-handler-audit.md`, and mutation-row names from
`collaboration/selfdev-mutations.md`. After the first run, fixture mechanics
(real triggers and AST recipe) were aligned with the target; no assertion was
removed or weakened.

## Commands

```
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' \
  python3 -B audit_holdouts/selfdev_probe_handler_audit_holdout.py \
  --checkout /tmp/r9/target
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' \
  python3 -B audit_holdouts/selfdev_probe_handler_audit_holdout.py \
  --checkout /tmp/r9/target_parent
cd /tmp/r9/target && python3 -B collaboration/validate_mutations.py
cd /tmp/r9/target && env GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory \
  GIT_CONFIG_VALUE_0='*' PYTHONDONTWRITEBYTECODE=1 HOME=/tmp/r9/home_self \
  bin/naroth self-test
```

Suite runs (normal clone at `b00dadf7`, normal `.git` directory):
`PYTHONPATH=/tmp/r9/plain_target/naroth:/tmp/r9/plain_target/naroth/tests
python3 -B -m unittest -q tests.test_naroth_cli`, run twice in
`/tmp/r9/plain_target/naroth` with separate empty `HOME` directories.

Earlier Worker 9 holdouts were run with the same `--checkout /tmp/r9/target`
and safe-directory environment.

## Holdout result at `b00dadf7`

`SUMMARY 10/10 PASS` (`/tmp/r9/holdout_final.log`). On parent `c52e2f80`:
`SUMMARY 1/10 PASS` (`/tmp/r9/holdout_parent.log`); only the clean control
(`PA10`) passes there.

| Case | Result at `b00dadf7` | Evidence |
| --- | --- | --- |
| PA1 claim rows and validator | PASS | 9 probe rows; validator rc=0; rows=1140 caught=1071 errored=69 survived=0 skipped=0 |
| PA2 inventory AST | PASS | AST handlers=286, current candidates=187; doc total candidates=239, fixed=52, open=0 |
| PA3 chat repo probe (row 15) | PASS | empty `.git` dir rc=1, coded `CliError`, step/path/original text present; ordinary dir rc=0 `needs-repo` |
| PA4 workspace list path (row 152) | PASS | tracked `../bad.py`: `CliError: workspace list step path failed for ../bad.py: ValueError: relative path required`, no listing |
| PA5 symbolic describe (row 127) | PASS | `CliError: native-planner symbolic step describe failed for calc.py 'sum even integers in values.': ValueError: synthetic symbolic description failure`; control refusal returns normally |
| PA6 skip module API (rows 34/50/56/64/129/150) | PASS | each of five literal labels count=1, path `calc.py`, example `line 1`, reason `ValueError: ...`; native-planner expression skip appears in `discover` scan with path/function/example/reason |
| PA7 skip E2E incomplete | PASS | JSON and plain runs rc=1, `status='incomplete'`, `probe_skipped_count=1`, `calc.py` named, plain output says incomplete and shows skipped count |
| PA8 skip true count | PASS | 45 unsupported functions: `probe_skipped_count=45`, `probe_skips` length 40 (cap), count greater than named list, status incomplete |
| PA9 skip does not swallow true positive | PASS | real defect `add` plus one skipped function: `discovered=1`, skip count=1, status incomplete |
| PA10 clean control | PASS | rc=0, `status='ok'`, no skip count or skips |

### Coded errors (rows 15, 127, 152)

- Row 15 (`chat.py` repository probe): an empty `.git` directory now exits 1
  with `naroth: error: chat repository-probe step resolve failed for <cwd>:
  CliError: target is not a Git repository: Git: fatal: not a git repository
  (or any of the parent directories): .git`. Step, path (the cwd), exception
  type (`CliError`), and original text are present, and no result is produced.
  An ordinary directory still returns no-repo cleanly (not a coded error). On
  the parent, the empty `.git` path returned rc=0 and was mislabeled
  `needs-repo`.
- Row 152 (`repo.py` tracked-file listing): a tracked invalid path `../bad.py`
  raises `CliError: workspace list step path failed for ../bad.py: ValueError:
  relative path required`. No file listing is returned. On the parent the same
  fixture returned a listing with `.naroth.json` and `calc.py` and skipped the
  bad path silently.
- Row 127 (`native_planner.py` symbolic description): a failing
  `synthesis65.describe` raises `CliError: native-planner symbolic step describe
  failed for calc.py 'sum even integers in values.': ValueError: synthetic
  symbolic description failure`. The normal refusal path still returns a tuple
  and does not raise. On the parent the same failure was replaced by the normal
  refusal tuple.

### Counted skips (rows 34, 50, 56, 64, 129, 150)

- All six handlers record `{step, path, function, example, reason}` with the
  true per-run count. Direct probes gave count 1 for each literal handler and a
  visible `native-planner expression` item at `calc.py:line 2` (`f0`,
  `ValueError: unknown name`) in the `discover` scan.
- End-to-end fixture (`calc.py: def f0(x): return x + missing0` with a unittest
  that calls it) exits 1 with `status='incomplete'`, `scan_incomplete=true`,
  `probe_skipped_count=1`, and `calc.py` in `probe_skips`; plain human output
  contains `incomplete` and `probe evidence skipped`. Parent returned rc=0,
  `status='ok'`, `scan_incomplete=false`, and no skip fields.
- Count truth: 45 unsupported functions produced count 45 with the named list
  capped at 40. Parent reported no skip count and status ok.
- True positive not swallowed: a fixture with a real `add(a, b): return a - b`
  defect plus one skipped function still had `discovered=1`, status incomplete,
  and the skip counted. Parent also discovered the defect but reported status ok
  and no skip.

## 62 safe-by-design calls

Reviewed all 62 rows in `probe-handler-audit.md` against their handlers and
call sites. Groups: candidate-edit parse/tokenize probes (rows 31, 32, 40, 41,
42, 48, 49, 61, 66, 68, 70, 71, 73, 74, 75, 76, 148, 149); bounded-interpreter
control/outcome signals (rows 38, 39, 44-47, 51-55, 62, 72, 116, 147, 187);
candidate validation/evaluation during discovery or evidence search (rows 60,
81, 84, 89, 92, 106, 132, 133, 134, 135, 136, 138, 140, 142, 145); literal
extraction with `_UNSET` (rows 121, 141); UI/terminal probes (rows 188-192);
chat EOF (row 16); session-directory collision retry (row 179); guarded dead
fallback (row 33).

- **Can change a user-visible result when they swallow:** yes, for many of the
  safe rows. Candidate-edit parse failures reject a repair candidate, so the
  planner can abstain or try another candidate where it might otherwise fix
  (rows 31, 32, 40-42, 48, 49, 61, 66, 68, 70, 71, 73-76, 148, 149).
  Bounded-candidate failures return `False`/not-passing and reject candidates
  or refuse repair (rows 60, 81, 84, 92, 132, 133, etc.); the refusal text says
  the target is outside supported candidates. Terminal-probe failures only
  change formatting (rows 188-192). The chat EOF and retry rows are normal
  control (16, 179). These do not create a false verified edit or claim a wrong
  repair in the probes.
- **Rows I disagree with as fully "safe by design":** rows 89, 106, 134, 135,
  136, 138, 140, 142, 145 (evidence-target candidate evaluation, e.g.
  `_slice_boundary_evaluate`, `_argument_default_evaluate`,
  `_dict_get_default_evaluate`, `_comparison_boundary_evaluate`,
  `_comparison_swap_evaluate`, `_string_method_evaluate`,
  `_string_case_evaluate`). They catch bounded-interpreter errors while
  searching for a defect evidence target and mark the candidate not passing.
  If every candidate fails this way, discovery returns no target and the run
  can report no defect without setting `incomplete`, the same failure mode that
  made rows 34/50/56/64/129/150 counted skips. I did not build a clean-result
  reproducer for these rows in this bounded pass, so I record this as a
  disagreement/residual risk, not a proven open defect. Row 141
  (`_sort_reverse_literal` returning `_UNSET` for unsupported dict literals) has
  the same pattern but only for invalid/unhashable literal test data, so I
  accept it as safe.

## Earlier Worker 9 rows re-run at `b00dadf7`

| Holdout | Result | Notes |
| --- | --- | --- |
| `selfdev_round45_incomplete_holdout.py` | 5/5 PASS | |
| `selfdev_round45_mutable2_holdout.py` | 3/3 PASS | |
| `selfdev_round45_swallow2_holdout.py` | 5/5 PASS | |
| `selfdev_round47_swallow3_holdout.py` | 8/8 PASS | |
| `selfdev_round48_gapfix_holdout.py` | 9/9 PASS | |
| `selfdev_unanalyzable_holdout.py` | 8/8 PASS | |
| `selfdev_round44_swallow_holdout.py` | 4/5 | SW4 hardcodes validator row count `1089`; actual `1140`; other four pass |
| `selfdev_mutation_record_fix_holdout.py` | 18/21 | three `row count=2` failures are holdout parser artifacts: it scans all Markdown tables, so result-summary tables repeat IDs `CS-request-discovery-gate`, `DG-request-discovery-gate`, `MN-gate-off`; validator sees one row each |
| `selfdev_silent_pass_holdout.py` | 5/6 | SP2 fails identically on parent `c52e2f80`; its subprocess mock returns a null payload to the patch-check step, pre-existing and unrelated to these nine fixes |

Row count and validator rules at `b00dadf7`: 1140 rows, no duplicate IDs, every
named test method exists, every old cell occurs exactly once, every target
function exists, outcomes valid, and no caught row is recorded with a test-error
result. Counts: caught=1071, errored=69, survived=0, skipped=0. Both dedicated
outcome rules (no duplicate/ambiguous old cell; caught not recorded as errored)
pass. AST inventory: 286 handlers, 239 candidates, 52 fixed, 187 by design,
0 open, 0 group (c); AST recount matches 286 handlers and 187 current candidates.

## Self-test and suite claim

- `bin/naroth self-test` at `b00dadf7`: rc=0,
  `NAROTH SELF-TEST PASSED`; baseline failed, after passed, original repo
  unchanged.
- `tests.test_naroth_cli`: **210 tests** in a normal clone at `b00dadf7`.
  First run: rc=0, `Ran 210 tests in 161.369s`, `OK` (`/tmp/r9/suite3.log`).
  Second run: rc=0, `Ran 210 tests in 156.999s`, `OK` (`/tmp/r9/suite5.log`).
  Both runs used the same normal clone with separate empty `HOME` directories;
  test count 210 and green status were repeated.
- A linked-worktree run (`/tmp/r9/target`) also collected 210 tests but had 2
  errors: `test_chat_small_talk_never_calls_task_runner` and
  `test_chat_capability_questions_get_voice_and_never_call_task_runner` create
  `ChatSession` with cwd in the checkout and hit `core.resolve_repo`'s rule that
  a linked worktree `.git` file is not a normal `.git` directory. This is the
  Git-ownership/worktree limitation, not a regression from `9ac2c157`; parent
  uses the same `core.resolve_repo` rule.
- **Could not verify:** the Worker 9 runs' exact timings (274.618s and 287.554s)
  or their exact directory layout. Worker 9 reported both runs used an ordinary
  directory because of the Git ownership mismatch in the cloud checkout. That
  weakens those two runs slightly for the two chat small-talk tests: in an
  ordinary directory with no `.git`, `ChatSession` takes the no-repo path
  instead of resolving the checkout as a repo. My normal-clone runs cover the
  repo-present path and pass all 210 tests; my linked-worktree run covers the
  linked-worktree limitation (2 errors). I did not reproduce the reported
  wall-clock times, but test count 210 and OK result were verified twice in a
  normal clone.

## Readiness

Previous readiness: **968/1000** (laptop CLI round 70).

- +9: nine probe handlers closed and verified: three coded errors (rows 15,
  127, 152) name step, path, type, original text and return no clean result;
  six counted skips show per-file example and true count, make selfdev
  `incomplete`/rc=1, keep count 45 over a 40-name cap, and still find a real
  defect. Holdout 10/10 at `b00dadf7`, parent 1/10; validator 1140/1071/69/0/0,
  AST 286/187, self-test pass, earlier rows pass (stale holdout checks aside).
- -1: safe-by-design disagreement on evidence-target candidate evaluation rows
  (89, 106, 134, 135, 136, 138, 140, 142, 145) that can drop a defect candidate
  without an incomplete marker; residual risk, not a proven clean-result bug.
- Suite caveat: the 210-test count and green result are verified in a normal
  clone; Worker 9's exact ordinary-directory runs/timings and the Docker path
  are not independently verified. No additional deduction beyond the above.

**976/1000** (`968 + 9 - 1 = 976`).

## Branch interaction with laptop CLI findings

Laptop CLI round 70 findings (verified type truncation in `selfdev.py`
`record_self_develop` gap id and failure keys) and Worker 9's nine fixes touch
the same file name `naroth/naroth_cli/selfdev.py` on separate branches, at
different code areas (type/key truncation vs. probe-skip summary/status lines
431 and 707-725). They do not interact logically: no shared defect, no masking,
and each branch's probes are independent. A merge may have textual conflict
risk in `selfdev.py`, but the findings are additive, not coupled.

## What could not be verified

- Worker 9's exact suite timings and their exact ordinary-directory layout;
  both used an ordinary directory because of the Git ownership mismatch in the
  cloud checkout. Effect: limited to the repo-present path of two chat
  small-talk tests; normal-clone verification covers that path and passes.
- A clean-result reproducer for the evidence-target safe-by-design rows listed
  above; only residual risk recorded.
- A mutation run of all 1140 rows (only validator plus the claimed counts at
  `b00dadf7`; I did not rerun all 1140 targeted tests).
- Docker-isolated test execution (not available here).
