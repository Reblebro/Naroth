# Suite Doctor round-9 native-checkpoint audit at `0b5816a`

- Branch audited: `work/suite-doctor` (read-only detached checkout).
- Exact commit audited: `0b5816a743e10bff9fd5696a2e821600d382604a`, parent `ae30605a8e643587bb0f026fd6308f8aad4f0aaa`.
- Diff `ae30605..0b5816a`: adds only `naroth/test_native_checkpoint_round9.py` (744 lines, 13 tests). No production file changed.
- The remote branch advanced after the start of this audit to `a17b8de0e05dd746146ffae956514b7fe4940c85` (parent `0b5816a`, adds only `naroth/test_residual_round10.py`). That later commit was not part of this audit and was not tested or reviewed here.

## Tests, skips, Docker, and coverage

- Focused `test_native_checkpoint_round9`: **Ran 13 tests in 226.176s**, `OK`.
- Full suite from the `0b5816a` detached checkout, using the per-command `safe.directory='*'` override for the detached-worktree Git ownership issue and temporary `coverage 7.18.0`: **Ran 1441 tests in 2592.423s**, `OK`; summary `total=1441 passed=1441 failed=0 errors=0 skipped=0 time=2593.47s`. The `1441 pass, 0 skipped` claim is accurate.
- Skip/hollow scan: no `skipTest`/`SkipTest`/skip decorator/`expectedFailure` in the new test file; all 13 tests have direct assertions and call real production functions or scripts. No hollow test was found, but five tests force decision gates/pass flags (below).
- Docker: `command -v docker` exits 1 and `docker version` prints `docker: command not found` with exit 127. The new test file contains no `docker` reference; its commit message claims no Docker cycle. The new tests use tiny native checkpoints and temporary files, not real Docker. The full suite still contains earlier fake-Docker fixture tests, not real Docker runs. PASS.
- Coverage report from the passing `0b5816a` full run (`coverage report --data-file=.cov0b --omit='test_*.py' --ignore-errors --precision=3`): **TOTAL 13446 statements, 317 missed, 13129 covered**, line coverage **13129/13446 = 97.6424%**. The coverage report's displayed percentage is branch-inclusive; the line arithmetic is 97.6424%. Matches Worker 6 exactly.
- **12 modules now have 0 missing lines:** confirmed: `focus.py`, `parallel_train75.py`, `intelligence.py`, `dialogue85.py`, `language_runtime88.py`, `native_conversation68.py`, `multiplicity_eval99.py`, `multiplicity_select99.py`, `praxis_select100.py`, `multiplicity_worker99.py`, `praxis_worker100.py`, `transfer79.py`. PASS.
- Checkpoints from real training: 12 tests use `train_tiny()` or `train_fixed_parent()`, which call real `native.train()` on tiny dimensions and then load/save real checkpoints (the fixed parent is a real `native.train` checkpoint saved at step 13050). `test_language_runtime_loads_trained_checkpoint_and_replies_neurally` uses real `language87.main()` training (250 steps) for its own `Brain`/tokenizer checkpoint, not `native.train`. So the claim is accurate for 12/13 tests; the language-runtime test still uses a real trained checkpoint, not a fake file.

## Forced-gate and weak tests: what they really prove

1. **`test_language_runtime_loads_trained_checkpoint_and_replies_neurally`** (`test_native_checkpoint_round9.py:277`; forced gate at lines 301-302). It patches `language_runtime88.gate` to `lambda value: True`, then loads the real 250-step `language87` checkpoint and checks model dimension, tokenizer merges/bytes, every checkpoint weight with `torch.equal`, real `language87.generate` output, `reply()` status/method/`neural is True`/answer equality, and a second unpatched load that raises `candidate failed language gate`. **What it proves:** real checkpoint load, tokenizer/weight restoration, generation, and reply formatting, plus the real gate rejects this low-quality report. **What it does not prove:** that the gate accepts a genuinely qualified model; the test also overwrites `report['checkpoint_sha256']` itself before load (lines 292-295), and the report-digest/raw-digest/model-shape guards are not tested (`LAN2` `language_runtime88.py:60`, `LAN3` `:62`, `LAN4` `:68` survive).
2. **`test_conversation_gate_saves_reloads_tiny_checkpoint_and_checks_replay`** (`test_native_checkpoint_round9.py:357`; forced pass flags at lines 371-392, patches at 405-406). It wraps real `conversation.score` and `code_check` but forces held-out/smoke pass flags and forces all code syntax/behavior flags true; it counts held/smoke calls, asserts real string answers, saved checkpoint step 101/config/lineage, report `passed`/`steps`, and an injected replay mismatch from the third patched smoke call. **What it proves:** real tiny training/save/load and checkpoint metadata, and that a changed score on the third call triggers the replay guard. **What it does not prove:** the real model passes the conversation gate (flags are forced), nor that the replay guard uses the actual reloaded weights: replacing `restored,_=native.load(a.out)` at `native_conversation68.py:183` with in-memory `m` (`CON2`) still passes all assertions. The test separately loads the saved checkpoint and checks its step/config/lineage.
3. **`test_multiplicity_worker_compose_and_selected_checkpoint_with_tiny_parent`** (`test_native_checkpoint_round9.py:574`; forced `m.plan`/`m.eligible`/`m.composite` at lines 588-590). It forces `eligible=True` and composite scores 0/10, runs real 1-step worker training on a real fixed tiny parent, wraps real `packed` and asserts `packed_calls == [8]`, and asserts the saved checkpoint step 13051/objective/validation-loss equals receipt selected replay loss, hash change, and selected history. **What it proves:** real compose packed path and real selected checkpoint save/load. **What it does not prove:** the eligibility/composite decision logic; removing `m.eligible(metric,base) and` at `multiplicity_worker99.py:54` (`MW2`) survives.
4. **`test_praxis_worker_selected_checkpoint_and_resume_with_tiny_parent`** (`test_native_checkpoint_round9.py:625`; forced `p.eligible` at line 647). It runs real 300-step Praxis training and a real resume from `resume.pt`, asserting selected step 300, checkpoint step 13350, manifest/parent hashes, changed candidate hash, and identical history/tokens/positions/candidate hash after resume. **What it proves:** real training, evaluation, checkpoint save, optimizer/RNG/history resume, and deterministic replay. **What it does not prove:** the eligibility predicate (`PW4` removing `p.eligible(...) and` at `praxis_worker100.py:46` survives), resume provenance validation (`PW1` `:25` survives), or saved checkpoint validation loss (`PW3` `:34` survives).
5. **`test_transfer79_selected_checkpoint_save_reload_with_tiny_warm_model`** (`test_native_checkpoint_round9.py:683`; forced rank wrapper at lines 701-717). It wraps real `transfer79.rank` but returns a forced improvement tuple for every non-base result, runs real 100-step training on a real tiny warm checkpoint, and asserts selected step 100, real checkpoint step/warm hash/lineage, and changed weights. **What it proves:** real training/save/load and that `rank` is called. **What it does not prove:** the real rank selection thresholds; changing `if k>best_key:` to `if True:` at `transfer79.py:108` (`TR1`) survives.

Other weak/synthetic test areas:

- **`test_multiplicity_eval_selected_nonparent_winner_with_tiny_checkpoint`** (`test_native_checkpoint_round9.py:430`) uses hand-written selection/arm receipts with a copied parent checkpoint as the `compose` winner; it runs real evaluation code on the real tiny parent. Its `preferred` assertion accepts either `parent` or `compose`; forcing `preferred="parent"` (`MEV2`) survives, and disabling the selected-artifact hash check at `multiplicity_eval99.py:84` (`MEV1`) survives.
- Resume-mismatch guards are untested in `focus.py:47` (`FOC1`), `intelligence.py:59` (`INT1`), and `parallel_train75.py:103` removing `check_identity(old,m)` (`PAR2`).
- The partial-matrix self-checks at `multiplicity_select99.py:49` (`MSE2`) and `praxis_select100.py:45` (`PSE2`) survive removal because all arms are already unavailable in the test fixture; the tests do not read `failure-isolation.json`.
- Stronger tests do kill real negative/guard mutations: `focus.py:65`/`intelligence.py:75` signal flags, `parallel_train75.py:103` grow, `dialogue85.py:178` replay guard both disabled and forced true (the test checks two real `generate_batch` calls), `language_runtime88.py:59` gate guard, `native_conversation68.py:156-157` non-finite loss guard, `native_conversation68.py:184` replay condition forced true (the test checks smoke call count), selection exception handlers, compose packed branch, worker selected loss, and Praxis resume `selected_step`.

## Covered vs remaining coverage, and reachability

Remaining 317 missing lines are in 14 files:

- `self_evolve97.py` 65: lines 273-281 and 303-366
- `selfdev_review97.py` 58: lines 22-56, 59-68, 71-79, 85-88
- `self_develop96.py` 51: lines 200-262
- `praxis_repair100.py` 35: lines 32-43, 45-65, 69-70
- `selfdev_transfer97.py` 34: lines 26-29, 31-57, 59-61
- `cognition_proposals97.py` 28: lines 50-61, 63-78
- `selfdev_import97.py` 21: lines 96-116
- `selfdev_full_regression97.py` 14: lines 1-5, 9-17
- `approve_language88.py` 4: lines 46-49
- `balanced.py` 2: lines 60, 74
- `activity_monitor.py` 2: lines 159, 182
- `develop.py` 1: line 56
- `continue78.py` 1: line 70
- `context80.py` 1: line 117

**`self_evolve97.py:273-281` is still uncovered and reachable.** It is the non-mutation `candidates()` branch (engine `"ollama"` or other non-mutation), which can be reached with a stub `subprocess.run` or a fake worker script and a temporary repo/state, without real Docker or an external model. The earlier audit already flagged it as reachable; this commit did not cover it.

Classification of the 317 remaining lines:

- **Clearly reachable with small local fixtures (at least 15 lines):** `self_evolve97.py:273-281` (9); `balanced.py:60` stop-handler and `:74` script entry (2); `develop.py:56` stop-handler (1); `continue78.py:70` best-step update (1); `context80.py:117` best-step update (1); `activity_monitor.py:182` script `main()` entry (1). These need tiny native checkpoints/temp files or a stubbed window/function, not Docker or external services.
- **Gate-dependent (4 lines):** `approve_language88.py:46-49` packaging after `gate(report)` requires a native language checkpoint that really passes the strict language gate (or a patched gate, which would not prove real evaluation). Not Docker-blocked, but not covered by any real fixture here.
- **Blocked by headless GUI (1 line):** `activity_monitor.py:159` empty-history Tk label needs a display/GUI window.
- **Blocked by Docker/sandbox/verified-chain prerequisites (297 lines):** `self_evolve97.py:303-366` (56, `cycle`), `selfdev_review97.py` 58 (`build`), `self_develop96.py` 51 (`cycle`), `praxis_repair100.py` 35 (`assess/main`), `selfdev_transfer97.py` 34 (`transfer`), `cognition_proposals97.py` 28 (`assess/main`), `selfdev_import97.py` 21 (`integrate`), `selfdev_full_regression97.py` 14 (sandbox regression script). These require Docker-style probe matrices, full regression sandbox runs, or complete verified candidate/transfer chains. Docker is absent and no round-9 test covers them. I did not prove all 297 impossible with elaborate fake fixtures; they are blocked by the unavailable real infrastructure/full-chain prerequisites, not verified unreachable.

So the 317 missing lines are not all blocked: at least 15 are clearly reachable, and 4 more are reachable only with a qualifying language checkpoint.

## Independent mutation probes

The exact 13 mutations behind Worker 6's `13/13 killed` claim are not recorded in the branch, commit message, or docs, so **13/13 cannot be verified**. I ran 29 independent targeted mutations across all 13 new tests in a temporary copy (`python3 -B -m unittest -q`, exact source replacements, restored after each run): **13 killed, 16 survived**. (Two Praxis worker probes initially timed out under load and were rerun alone; both survived.)

Confirmed surviving mutants (file:line, mutation, test):

| Mutant file:line | Mutation | Round-9 test (test file line) |
|---|---|---|
| `focus.py:47` | disable `Resume requires same dataset, objective and batch` guard | `test_focus_resume_from_tiny_training_and_signal_stop` (105) |
| `parallel_train75.py:103` | remove `check_identity(old,m)` (leave `m=grow(old)`) | `test_parallel_train75_no_warm_grows_tiny_checkpoint` (151) |
| `intelligence.py:59` | disable `Incompatible training checkpoint` guard | `test_intelligence_resume_signal_and_benchmark_with_tiny_checkpoint` (181) |
| `language_runtime88.py:60` | disable report/checkpoint identity guard | `test_language_runtime_loads_trained_checkpoint_and_replies_neurally` (277) |
| `language_runtime88.py:62` | disable raw checkpoint sha256 guard | same (277) |
| `language_runtime88.py:68` | disable unexpected-model-shape guard | same (277) |
| `native_conversation68.py:183` | replace `restored,_=native.load(a.out)` with in-memory `m` | `test_conversation_gate_saves_reloads_tiny_checkpoint_and_checks_replay` (357) |
| `multiplicity_eval99.py:84` | disable selected-artifact hash `require` | `test_multiplicity_eval_selected_nonparent_winner_with_tiny_checkpoint` (430) |
| `multiplicity_eval99.py:94` | force `preferred="parent"` | same (430) |
| `multiplicity_select99.py:49` | remove `incomplete matrix gate` partial `m.require` | `test_multiplicity_select_records_missing_worker_exception` (504) |
| `praxis_select100.py:45` | remove `missing worker` partial `p.require` | `test_praxis_select_records_missing_worker_exception` (540) |
| `multiplicity_worker99.py:54` | remove `m.eligible(metric,base) and` from selection | `test_multiplicity_worker_compose_and_selected_checkpoint_with_tiny_parent` (574) |
| `praxis_worker100.py:25` | disable resume provenance `p.require` | `test_praxis_worker_selected_checkpoint_and_resume_with_tiny_parent` (625) |
| `praxis_worker100.py:34` | set saved `validation_loss=0.0` | same (625) |
| `praxis_worker100.py:46` | remove `p.eligible(score,base) and` from selection | same (625) |
| `transfer79.py:108` | change `if k>best_key:` to `if True:` | `test_transfer79_selected_checkpoint_save_reload_with_tiny_warm_model` (683) |

Confirmed killed probes (13): `focus.py:65` stop flag; `parallel_train75.py:103` `m=old` replacing grow; `intelligence.py:75` stop flag; `dialogue85.py:178` replay guard disabled and forced true; `language_runtime88.py:59` gate guard; `native_conversation68.py:156-157` non-finite loss guard; `native_conversation68.py:184` replay condition forced true; `multiplicity_select99.py:39-40` exception handler re-raised; `praxis_select100.py:39` exception handler re-raised; `multiplicity_worker99.py:48` compose branch removed; `multiplicity_worker99.py:41` validation-loss zeroed; `praxis_worker100.py:28` resume selected step zeroed.

## New defects and unverified items

- No production code changed; no new production defect found.
- Test-strength defects: forced gate/predicate tests above; five forced tests still run real checkpoint code and check real checkpoint outputs, but their forced predicates hide survivors (digest/shape guards, replay reload bypass, eligibility/rank predicates, saved validation loss, provenance guard). Several negative guard tests are missing. `test_multiplicity_eval` has weak `preferred` and hash-guard coverage.
- No source-tree `cases.json` leak like round 8 was found in the new tests; they use temporary directories.
- Unverified: exact `13/13` mutation list (not recorded); 297 infrastructure-blocked lines were classified but not individually proven impossible with elaborate fakes; `approve_language88.py:46-49` gate-passing reachability; and the later unaudited remote commit `a17b8de` (round 10).

## PASS/FAIL summary

1. Exact hash `0b5816a743e10bff9fd5696a2e821600d382604a` and test-only diff (only new `test_native_checkpoint_round9.py`, 13 tests): **PASS**.
2. Full suite 1441/1441 passed, 0 skipped: **PASS**. (Focused 13/13 passed in 226s.)
3. Coverage 13129/13446 = 97.6424%, 317 missing, 12 modules zero missing: **PASS**.
4. Checkpoints from real training: **PASS with caveat** — 12 tests use real `native.train` checkpoints; `language_runtime` uses a real `language87.main` trained checkpoint, not `native.train`.
5. Docker absent and no real Docker cycle claimed: **PASS** — `docker version` exit 127/not found; new test file has no Docker reference.
6. Forced-gate tests sound as claimed: **PARTIAL/FAIL on strength** — all still run real checkpoint training/load/evaluation and check real outputs, but they force decision/gate predicates and allow the survivors listed above; `CON2`, `LAN2/3/4`, `MW2`, `PW1/3/4`, and `TR1` show real gaps.
7. `13/13 mutations killed`: **FAIL / unverified** — exact 13 list is not recorded; 29 probes gave 13 killed and 16 survived. `self_evolve97.py:273-281` is still uncovered and reachable; remaining 317 are not all blocked (at least 15 clearly reachable, 4 gate-dependent).

## Suggested follow-up for Worker 6

1. Cover `self_evolve97.py:273-281` with a stub worker/subprocess pathway, and the reachable `balanced.py:60,74`, `develop.py:56`, `continue78.py:70`, `context80.py:117`, and `activity_monitor.py:182`.
2. Strengthen round-9 tests: test resume/provenance/digest/shape/evidence guards with negative fixtures; replace the forced gate/predicate checks with real boundary fixtures or separately test the gate predicates; assert real replay after reload instead of injecting mismatch; assert `preferred` directly; test checkpoint validation loss and selected artifact hash mismatch; stop treating partial-matrix self-checks as tested unless `failure-isolation` is asserted.
3. Record the exact 13 mutations and results if claiming `13/13 killed`, and state clearly which lines remain blocked by real Docker/full-regression prerequisites.

## Audit artifact changes

- Added this audit note. No repository test or production file was changed. Disposable checkout and temporary mutation/coverage files were removed after the audit.
