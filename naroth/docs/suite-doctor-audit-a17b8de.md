# Suite Doctor round-10 residual-line audit at `a17b8de`

- Branch audited: `work/suite-doctor` (read-only detached checkout).
- Exact commit audited: `a17b8de0e05dd746146ffae956514b7fe4940c85`, parent `0b5816a743e10bff9fd5696a2e821600d382604a`.
- Diff `0b5816a..a17b8de`: adds only `naroth/test_residual_round10.py` (423 lines, 8 tests). No production file changed.
- Commit message: `Cover final residual lines with real tests` (mentions approval packaging, training stop handlers, activity history GUI and CLI paths, and selected checkpoint saves for continuation runs).

## Tests, skips, Docker, and coverage

- Focused `test_residual_round10`: **Ran 8 tests in 58.091s**, `OK`.
- Full suite from the `a17b8de` detached checkout, using the per-command `safe.directory='*'` override and temporary `coverage 7.18.0`: **Ran 1449 tests in 1771.170s**, `OK`; summary `total=1449 passed=1449 failed=0 errors=0 skipped=0 time=1771.97s`. The `1449 pass, 0 skipped` claim is accurate.
- Skip/hollow scan: no `skipTest`/`SkipTest`/skip decorator/`expectedFailure` in the new test file; no `docker` reference; all 8 tests have direct assertions and call production code or scripts. No wholly hollow test was found, but four tests force gate/rank decisions or use fake Tk widgets, and the forced tests allow hollow decision branches (below).
- Docker: `command -v docker` exits 1 and `docker version` exits 127 (`docker: command not found`). No real Docker cycle is claimed or used by the new tests.
- Coverage report from the passing full run (`coverage report --data-file=.cova17 --omit='test_*.py' --ignore-errors --precision=3 --show-missing`): **TOTAL 13446 statements, 306 missed, 13140 covered**, line coverage **13140/13446 = 97.7242%** (the report's branch-inclusive TOTAL percentage is 95.429%). Matches Worker 6 exactly.
- **All 11 residual target lines are covered:** `approve_language88.py:46-49` (4), `balanced.py:60,74` (2), `activity_monitor.py:159,182` (2), `develop.py:56` (1), `continue78.py:70` (1), `context80.py:117` (1). PASS.
- **The six target files have 0 missing lines:** `approve_language88.py` 42 stmts/0 miss, `balanced.py` 67/0, `activity_monitor.py` 148/0, `develop.py` 62/0, `continue78.py` 61/0, `context80.py` 107/0. PASS.
- Remaining 306 missing lines are in 8 files: `self_evolve97.py` 65, `selfdev_review97.py` 58, `self_develop96.py` 51, `praxis_repair100.py` 35, `selfdev_transfer97.py` 34, `cognition_proposals97.py` 28, `selfdev_import97.py` 21, `selfdev_full_regression97.py` 14.

## Forced-gate, forced-rank, and other new tests: what they prove

1. **`test_approve_language88_packages_real_candidate_and_report`** (`test_residual_round10.py:64`) patches **only** `approval.gate` to `lambda report: True` at line 80. It builds a real `torch.save` checkpoint from an **untrained** `language87.Brain`/empty tokenizer (random weights, not a trained model), runs real `approval.main()`, and checks: exact output file list (`SHA256.txt`, `candidate.pt`, `report.json`); exact candidate bytes and SHA-256 digest; exact `SHA256.txt` contents; report keys, result keys, and real evaluation invariants (`total>0`, `len(details)==total`, answer counts sum to total, conditional bounds); `research_gate is False`; and `APPROVAL ` output. **What it proves:** real checkpoint packaging, byte-exact copy, digest file, and real evaluation/report generation on a real saved model. **Weak/hollow gaps:** it does not prove the real language gate accepts any model; removing the `if not gate(report)` guard (`approve_language88.py:45`) survives (`AL1`), and hard-coding `research_gate=False` at `:43` survives (`AL4`). Evaluation assertions are structural bounds only, not exact expected scores, so a fabricated structurally valid report could pass. Gate and digest/package writes are otherwise strong (`AL2`, `AL3` killed).
2. **`test_continue78_selected_checkpoint_save_with_real_evaluation`** (`test_residual_round10.py:328`) wraps real `continue78.rank` but returns a forced improvement tuple for every non-base observation (lines 334-337), then runs real 100-step training from a real tiny `native.train` warm checkpoint in a temporary workspace. It checks: `rank` called at least twice; report `selected_step=100`, `steps=100`, `mode=language`; loaded checkpoint config equals base config; saved step `ck['step']+100`; `strategy='language'`; exact lineage (`base_sha256`, `base_step`); and weights differ from the base model. **What it proves:** real training, evaluation call, selected checkpoint save/load, strategy/lineage metadata, and changed weights. **Hollow gaps:** the real rank values are collected but never asserted. Changing `if k>best_key:` to `if True:` at `continue78.py:69` survives (`CO2`); making `rank` return `retained=False` (hollow rank decision) also survives because the wrapper forces the observed first tuple item true (`CO3`). Removing `save_candidate()` at `:70` is killed (`CO1`).
3. **`test_context80_selected_checkpoint_save_with_real_evaluation`** (`test_residual_round10.py:375`) similarly forces the rank comparison (lines 381-384), runs real 100-step training from a real tiny warm checkpoint, and checks: `rank` called at least twice; report `selected_step=100`, `steps=100`; `research_gate` is a `bool`; test context total `>0`; restored config equals base config; saved step `ck['step']+100`; `strategy='context80'`; lineage `base_step`; and weights differ. **What it proves:** real training, evaluation, selected checkpoint save/load, and metadata. **Hollow gaps:** `if k>best_key:` to `if True:` at `context80.py:116` survives (`CX2`), hollow `rank` with `retained=False` at `:83` survives (`CX4`), and hard-coding `"research_gate": True` at `:125` survives because the test asserts only `isinstance(..., bool)` (`CX3`). Removing `save()` at `:117` is killed (`CX1`).
4. **`test_balanced_stop_handler_stops_real_training_loop`** (`test_residual_round10.py:110`) trains a real tiny model, resumes for 6 steps, and sends a real `SIGTERM` from `_SignalStream.write` when `"paired_loss"` is printed during the resumed save. It asserts the signal fired, metrics steps `[1,2,5]`, and latest checkpoint step 5, objective `balanced-v1`, batch 2, lineage step 1. Strong: real signal, real files, real checkpoint; disabling the stop flag at `balanced.py:60` is killed (`BA1`).
5. **`test_balanced_main_success_runs_real_training`** (`test_residual_round10.py:141`) runs `balanced.py` as `__main__` with a real tiny model and asserts latest/step-1/step-2 checkpoint files, metric steps `[1,2]` with float losses, `seconds ` output, and checkpoint step 2/objective `balanced-v1`. Removing `train(a)` at `balanced.py:74` is killed (`BA2`).
6. **`test_activity_window_empty_history_message`** (`test_residual_round10.py:167`) passes a real SQLite history path to real `activity_monitor.window()` but replaces `tkinter` with **fake widgets/Root** (lines 168-231). It checks one root, `mainloop` called, `after(5000, ...)`, exact empty-history label text, and `wraplength=480`. **What it proves:** real `window()` refresh wiring and exact empty-history text through fake widgets. **Limit:** it does not prove real Tk rendering or display behavior; changing the label text at `activity_monitor.py:159` is killed (`AC1`).
7. **`test_activity_main_guard_collects_real_history`** (`test_residual_round10.py:247`) runs `activity_monitor.py collect` as `__main__` against a real temp JSON report and SQLite DB; checks one history row, version 1, exact snapshot SHA-256/diagnostics 7, and missing mailbox receipt. Removing `main()` at `activity_monitor.py:182` is killed (`AC2`).
8. **`test_develop_stop_handler_stops_real_training_loop`** (`test_residual_round10.py:273`) trains a real tiny genesis/corpus, resumes for 5 steps, and sends a real `SIGTERM` when `"Step "` is printed on step 3. It asserts the signal fired, metrics steps `[1,2,3]`, latest checkpoint step 3, lineage `genesis_step=1`, batch 1. Disabling the stop flag at `develop.py:56` is killed (`DE1`).

## Independent mutation probes

Worker 6 claims `11/11 mutations killed`. The exact 11 mutations are not recorded in the commit message, branch docs, or new test file, so **11/11 cannot be verified**. I ran 16 independent targeted mutations across the 8 new tests in a temporary copy (exact source replacements, restored after each run): **9 killed, 7 survived**.

Confirmed survivors (file:line, mutation, new test line):

| Mutant file:line | Mutation | New test (file line) |
|---|---|---|
| `approve_language88.py:45` | disable gate failure guard (`if False: raise SystemExit(...)`) | `test_approve_language88_packages_real_candidate_and_report` (64) |
| `approve_language88.py:43` | force `research_gate=False` instead of `passes(results,c)` | same (64) |
| `continue78.py:69` | change `if k>best_key:` to `if True:` | `test_continue78_selected_checkpoint_save_with_real_evaluation` (328) |
| `continue78.py:40` | hollow rank: set `retained=False` | same (328) |
| `context80.py:116` | change `if k>best_key:` to `if True:` | `test_context80_selected_checkpoint_save_with_real_evaluation` (375) |
| `context80.py:125` | force `"research_gate": True` | same (375) |
| `context80.py:83` | hollow rank: force returned first tuple item `False` | same (375) |

Confirmed killed probes (9): `approve_language88.py:47` candidate bytes emptied (`AL2`); `approve_language88.py:49` SHA256 text wrong (`AL3`); `balanced.py:60` stop flag left false (`BA1`); `balanced.py:74` `train(a)` removed (`BA2`); `activity_monitor.py:159` empty-history label text changed (`AC1`); `activity_monitor.py:182` `main()` removed (`AC2`); `develop.py:56` stop flag left false (`DE1`); `continue78.py:70` `save_candidate()` removed (`CO1`); `context80.py:117` `save()` removed (`CX1`).

## Remaining 306 missing lines: reachable vs blocked

Production code is unchanged since `0b5816a`, so the missing set is the previous 317 minus the 11 newly covered lines.

- **Clearly reachable with a small local fixture (9 lines): `self_evolve97.py:273-281`.** This is still uncovered by the project suite. I verified reachability without Docker with a temporary Git repo, a local `subprocess.run` stub that writes `model.patch`, and an `OSError` stub for the exception path. A coverage probe over the real `candidates()` function executed **all nine lines 273-281**, yielded `('external-model', patch)` on success, and returned cleanly on the error path. No Docker or external model was used.
- **Not straightforwardly reachable with small fixtures (297 lines in 8 infrastructure/full-chain ranges):** `self_evolve97.py:303-366` (56, `cycle`), `selfdev_review97.py:22-88` (58, `build`), `self_develop96.py:200-262` (51, `cycle`), `praxis_repair100.py:32-43,45-70` (35, `assess`/`main`), `selfdev_transfer97.py:26-61` (34, transfer/preflight path), `cognition_proposals97.py:50-61,63-78` (28, `assess`/`main`), `selfdev_import97.py:96-116` (21, `integrate`), `selfdev_full_regression97.py:1-17` (14, sandbox regression script hard-coding `/work`). These paths depend on Docker-style probe/regression sandboxes, complete verified candidate/transfer chains, native model checkpoints, or `/work` container layout. They could be exercised only with elaborate fakes of `observe`/`sandbox`/`full_tests`/candidate chains, or with real Docker/full regression; I did not prove all 297 impossible with such fakes. They are infrastructure/full-chain blocked in practice, not verified unreachable.
- The earlier gate-dependent `approve_language88.py:46-49` and headless-GUI `activity_monitor.py:159` are now covered by patching the gate and using fake Tk widgets, respectively. Those two blocks were overcome by test doubles, not by real gate/GUI evidence.

## New defects and unverified items

- No production code changed; no new production defect found.
- Test-strength defects: forced gate/rank tests still check real checkpoint save/load metadata and real candidate/report files, but they would pass with hollow gate or rank implementations (`AL1`, `AL4`, `CO2`, `CO3`, `CX2`, `CX3`, `CX4`). The approval test uses an untrained random checkpoint and only structural evaluation assertions. The activity window test uses fake Tk widgets, so it does not check real rendering.
- Unverified: exact `11/11` mutation list (not recorded); `self_evolve97.py:273-281` remains uncovered; the 297 infrastructure/full-chain lines were classified but not individually proven impossible with elaborate fakes; no real gate-passing checkpoint or real Tk display was tested.

## PASS/FAIL summary

1. Exact hash `a17b8de0e05dd746146ffae956514b7fe4940c85` and test-only diff (only new `test_residual_round10.py`, 8 tests, 423 lines): **PASS**.
2. Full suite 1449 passed, 0 skipped: **PASS**. (Focused 8/8 passed in 58s.)
3. Coverage 13140/13446 = 97.7242%, 306 missing, all 11 residual target lines covered, six target files 0 missing: **PASS**.
4. Forced-gate/forced-rank tests check real checkpoint values and written package files: **PASS with caveat** — checkpoint/package checks are real and strong, but hollow rank/gate branches survive above; approval uses an untrained checkpoint and activity uses fake Tk.
5. `11/11 mutations killed`: **FAIL / unverified** — exact 11 list is not recorded; 16 probes gave 9 killed and 7 survived.
6. Reachability: `self_evolve97.py:273-281` is still uncovered and reachable (all 9 lines proved with a local stub); the other 297 lines are infrastructure/full-chain dependent and not proven unreachable.

## Suggested follow-up for Worker 6

1. Cover `self_evolve97.py:273-281` with a local stub-worker test (no Docker), as verified above.
2. Strengthen round-10 tests: test the negative gate path without patching, assert real `research_gate` outcomes and exact report values, test rank selection with at least two evaluation checkpoints and real rank ordering, and assert real `rank` results instead of forcing the comparison; if keeping fake Tk, do not claim real GUI behavior.
3. Record the exact 11 mutations and results if claiming `11/11 killed`, and state clearly which lines remain blocked by real Docker/full-regression prerequisites.

## Audit artifact changes

- Added this audit note. No repository test or production file was changed. Disposable checkout and temporary mutation/coverage/probe files were removed after the audit.
