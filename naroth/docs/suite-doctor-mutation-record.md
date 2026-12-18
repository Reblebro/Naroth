# Suite Doctor mutation record and missing-line classification

This record covers Worker 7 audit findings for commits `48e0a30` and `ae30605`,
and includes the mutation work from `0b5816a` (round 9) and `a17b8de` (round 10).
Reproduction method for every row: copy `naroth/` to a temporary directory, replace
the exact `old` string with the exact `new` string exactly once, run the listed single
unittest method with `PYTHONDONTWRITEBYTECODE=1`, and restore the file. Each round-8
row below was run against this branch after strengthening the test; all round-8 rows
returned non-zero (mutant killed).

## Round 8 targeted probes and new reachability test mutation (33 rows: 31 audited survivors + 1 audited killed probe + 1 new test mutation)

| # | File:line | Exact mutation (old -> new) | Killing test (`test_backlog_round8.py`) | Result |
|---|---|---|---|---|
| 0 | `selfdev_historical97.py:5` | `if script.name not in ("selfdev_import97.py","test_selfdev_import97.py"):raise ValueError("unsupported script")` -> `if False:raise ValueError("unsupported script")` | `SelfdevScriptTests.test_historical_wrapper_runs_allowed_script_only` | KILLED (rc=1) |
| 1 | `selfdev_historical97.py:6` | `sys.path.insert(0,str(script.parent));sys.path.insert(0,str(base))` -> `sys.path.insert(0,str(base))` | `SelfdevScriptTests.test_historical_wrapper_runs_allowed_script_only` | KILLED (rc=1) |
| 2 | `selfdev_historical97.py:6` | `sys.path.insert(0,str(script.parent));sys.path.insert(0,str(base))` -> `sys.path.insert(0,str(script.parent))` | `SelfdevScriptTests.test_historical_wrapper_runs_allowed_script_only` | KILLED (rc=1) |
| 3 | `selfdev_historical97.py:7` | `sys.argv[0]=str(script)` -> `pass` | `SelfdevScriptTests.test_historical_wrapper_runs_allowed_script_only` | KILLED (rc=1) |
| 4 | `selfdev_behavior97.py:10` | `if not 1<=len(rows)<=64:raise ValueError("request count")` -> `if False:raise ValueError("request count")` | `SelfdevScriptTests.test_behavior_worker_reports_valid_and_rejects_invalid_observation` | KILLED (rc=1) |
| 5 | `selfdev_behavior97.py:14` | `type(value) is str and len(value)<=128` -> `type(value) is str` | `SelfdevScriptTests.test_behavior_worker_reports_valid_and_rejects_invalid_observation` | KILLED (rc=1) |
| 6 | `selfdev_behavior97.py:16` | `tests=2,passed=True` -> `tests=3,passed=True` | `SelfdevScriptTests.test_behavior_worker_reports_valid_and_rejects_invalid_observation` | KILLED (rc=1) |
| 7 | `selfdev_behavior97.py:7` | `\nos.dup2(1,2)\n` -> `\npass\n` | `SelfdevScriptTests.test_behavior_worker_reports_valid_and_rejects_invalid_observation` | KILLED (rc=1) |
| 8 | `selfdev_behavior97.py:8` | `sys.path.insert(0,"/work")` -> `pass` | `SelfdevScriptTests.test_behavior_worker_reports_valid_and_rejects_invalid_observation` | KILLED (rc=1) |
| 9 | `selfdev_harness97.py:31` | `raise SystemExit(not r.wasSuccessful())` -> `raise SystemExit(0)` | `SelfdevScriptTests.test_harness_runs_cases_and_prints_receipt` | KILLED (rc=1) |
| 10 | `selfdev_harness97.py:30` | `passed=r.wasSuccessful()` -> `passed=True` | `SelfdevScriptTests.test_harness_runs_cases_and_prints_receipt` | KILLED (rc=1) |
| 11 | `selfdev_harness97.py:28` | `cls=Regression if CONFIG["regression"] else Cases` -> `cls=Cases` | `SelfdevScriptTests.test_harness_runs_cases_and_prints_receipt` | KILLED (rc=1) |
| 12 | `selfdev_harness97.py:10` | `    def test_first(self):self.check(CONFIG["rows"][::2])\n    def test_second(self):self.check(CONFIG["rows"][1::2])` -> `    def test_first(self):self.check(CONFIG["rows"][1::2])\n    def test_second(self):self.check(CONFIG["rows"][::2])` | `SelfdevScriptTests.test_harness_runs_cases_and_prints_receipt` | KILLED (rc=1) |
| 13 | `selfdev_harness97.py:15` | `                self.assertEqual(getattr(importlib.import_module(module),fn)(*args),expected)` -> `                getattr(importlib.import_module(module),fn)(*args)` | `SelfdevScriptTests.test_harness_runs_cases_and_prints_receipt` | KILLED (rc=1) |
| 14 | `first_session.py:102` | `return 0 if report['status']=='pass' else 1` -> `return 1` | `SessionEdgeTests.test_first_session_script_entrypoint_exits_with_report` | KILLED (rc=1) |
| 15 | `first_session.py:89` | `ok = checks['models_passed']==checks['models_total'] and checks['repairs_passed']==checks['repairs_total'] and checks['comprehension_passed']` -> `ok = checks['comprehension_passed']` | `SessionEdgeTests.test_first_session_collect_captures_comprehension_error` | KILLED (rc=1) |
| 16 | `first_session.py:90` | `status='pass' if ok else 'needs_review'` -> `status='needs_review'` | `SessionEdgeTests.test_first_session_collect_captures_comprehension_error` | KILLED (rc=1) |
| 17 | `collaboration_dashboard.py:37` | `sum(r['status']!='unchanged' for r in data['diagnostics']['frame_changes'])` -> `len(data['diagnostics']['frame_changes'])` | `CollaborationTests.test_dashboard_renders_frame_changes_and_programming_facts` | KILLED (rc=1) |
| 18 | `collaboration_dashboard.py:38` | `sum(r['status']!='unchanged' for r in data['diagnostics']['run_changes'])` -> `0` | `CollaborationTests.test_dashboard_renders_frame_changes_and_programming_facts` | KILLED (rc=1) |
| 19 | `run_full_suite.py:41` | `passed = total - failed - errors - skipped` -> `passed = total - failed - errors` | `SuiteRunnerTests.test_main_success_inserts_root_and_prints_summary` | KILLED (rc=1) |
| 20 | `run_full_suite.py:40` | `skipped = len(result.skipped)` -> `skipped = 0` | `SuiteRunnerTests.test_main_success_inserts_root_and_prints_summary` | KILLED (rc=1) |
| 21 | `local_verification66.py:23` | `ok = response.status == 200 and len(body) <= LIMIT and marker in body` -> `ok = response.status == 200 and len(body) <= LIMIT` | `LocalVerificationEntryTests.test_script_entrypoint_writes_verification_report` | KILLED (rc=1) |
| 22 | `local_verification66.py:23` | `ok = response.status == 200 and len(body) <= LIMIT and marker in body` -> `ok = len(body) <= LIMIT and marker in body` | `LocalVerificationEntryTests.test_script_entrypoint_writes_verification_report` | KILLED (rc=1) |
| 23 | `flow_demo40.py:41` | `before_supported=sum(r['before']['supported'] for r in rows)` -> `before_supported=0` | `LocalScriptEdgeTests.test_flow_demo40_reports_unsupported_previous_analysis` | KILLED (rc=1) |
| 24 | `verification_demo20.py:25` | `'modules':len(sd.MODULES)` -> `'modules':1` | `LocalScriptEdgeTests.test_verification_demo20_entrypoint_redirects_report` | KILLED (rc=1) |
| 25 | `verification_demo20.py:25` | `'file_review_case_opportunities':coarse` -> `'file_review_case_opportunities':1` | `LocalScriptEdgeTests.test_verification_demo20_entrypoint_redirects_report` | KILLED (rc=1) |
| 26 | `verification_demo20.py:25` | `'integrity_ok':topics.verify(db)['ok']` -> `'integrity_ok':True` | `LocalScriptEdgeTests.test_verification_demo20_entrypoint_redirects_report` | KILLED (rc=1) |
| 27 | `speed_benchmark11.py:36` | `integrity=topics.verify(db)` -> `integrity={'ok':True}` | `LocalScriptEdgeTests.test_benchmark_and_speed_storage_entrypoints` | KILLED (rc=1) |
| 28 | `refinement_benchmark.py:27` | `'integrity':topics.verify(db)['ok']` -> `'integrity':True` | `LocalScriptEdgeTests.test_refinement_benchmark_entrypoint` | KILLED (rc=1) |
| 29 | `runtime_profile.py:66` | `return {'topic':topic,'knowledge':kid,'checkpoint':cp}` -> `return {'topic':topic,'knowledge':kid,'checkpoint':0}` | `SelfdevScriptTests.test_runtime_profile_main_tunes_and_records_real_profile` | KILLED (rc=1) |
| 30 | `topic_benchmark.py:19` | `correct=sum(r['match'] for r in rows)` -> `correct=len(rows)` | `SelfdevScriptTests.test_topic_benchmark_entrypoint_uses_small_real_fixture` | KILLED (rc=1) |
| 31 | `candidate_demo25.py:36` | `integrity=topics.verify(b)['ok']` -> `integrity=True` | `SelfdevScriptTests.test_candidate_demo25_entrypoint_compares_old_and_new_memory` | KILLED (rc=1) |
| 32 | `self_evolve97.py:280` | `if patch:yield "external-model",patch` -> `if patch:pass` | `SessionEdgeTests.test_candidates_external_model_branch_uses_fake_subprocess_worker` | KILLED (rc=1) |

Rows 1-31 are the 31 audited survivor mutations across the strengthened round-8 tests;
row 0 is the one audited probe already killed by the allowlist test; row 32 checks the new
`self_evolve97.candidates()` external-model test added for the reachable missing lines.
`test_behavior_worker_reports_valid_and_rejects_invalid_observation` and
`test_harness_runs_cases_and_prints_receipt` now copy the script and `cases.json` to a
per-test temporary directory and never write `ROOT/cases.json`.

## Round 7 mutations reviewed by Worker 7 at `ae30605`

| File:line | Exact mutation | Killing test (`test_backlog_round7.py`) | Result |
|---|---|---|---|
| `self_evolve97.py:51` | remove `type(v) is not type(row[-1]) or` (leave `if v!=row[-1]`) | `test_verify_observations_rejects_type_only_mismatch` (line 567) | KILLED (Worker 7 audit rerun; prior Worker 6 run also killed) |
| `self_evolve97.py:51` | `index=i` -> `index=0` in failure rows | `test_evolve_run_probe_observe_and_all_results_with_docker_fixture` (line 500) | KILLED (Worker 7 audit rerun; prior Worker 6 run also killed) |
| `selfdev_import97.py:93` | `set(counts)==set(required)` -> `set(required)<=set(counts)` | `test_full_tests_rejects_extra_key_non_integer_and_development_shortfall` (line 586) | KILLED (Worker 7 audit rerun; prior Worker 6 run also killed) |
| `selfdev_import97.py:93` | remove `type(counts[k]) is int and` | same (line 586) | KILLED (Worker 7 audit rerun; prior Worker 6 run also killed) |
| `selfdev_import97.py:92` | `development=30` -> `development=29` | same (line 586) | KILLED (Worker 7 audit rerun; prior Worker 6 run also killed) |

## Round 9 work in `0b5816a743e10bff9fd5696a2e821600d382604a`

| # | File | Exact mutation (old -> new) | Killing test | Result |
|---|---|---|---|---|
| 1 | `focus.py` | `nonlocal stopped;stopped=True` -> `nonlocal stopped;stopped=False` | `test_focus_resume_from_tiny_training_and_signal_stop` | KILLED (rc=1) |
| 2 | `parallel_train75.py` | `m=grow(old);check_identity(old,m)` -> `m=old;check_identity(old,m)` | `test_parallel_train75_no_warm_grows_tiny_checkpoint` | KILLED (rc=1) |
| 3 | `intelligence.py` | `nonlocal stopped;stopped=True` -> `nonlocal stopped;stopped=False` | `test_intelligence_resume_signal_and_benchmark_with_tiny_checkpoint` | KILLED (rc=1) |
| 4 | `dialogue85.py` | `raise ValueError("checkpoint replay mismatch")` -> `pass` | `test_dialogue85_replay_mismatch_after_real_candidate_save` | KILLED (rc=1) |
| 5 | `language_runtime88.py` | `text=generate(m,tok,[message],limit=80)[0]` -> `text=""` | `test_language_runtime_loads_trained_checkpoint_and_replies_neurally` | KILLED (rc=1) |
| 6 | `native_conversation68.py` | `if not torch.isfinite(loss):` -> `if False and not torch.isfinite(loss):` | `test_conversation_nonfinite_loss_guard_with_tiny_checkpoint` | KILLED (rc=1) |
| 7 | `native_conversation68.py` | `if score(restored,SMOKE)!=candidate['smoke']:` -> `if False:` | `test_conversation_gate_saves_reloads_tiny_checkpoint_and_checks_replay` | KILLED (rc=1) |
| 8 | `multiplicity_eval99.py` | `else:m.require(d["arms"][d["winner"]]["candidate_sha256"]==d["winner_sha256"],"selected artifact hash")` -> `else:m.require(d["arms"][d["winner"]]["candidate_sha256"]!=d["winner_sha256"],"selected artifact hash")` | `test_multiplicity_eval_selected_nonparent_winner_with_tiny_checkpoint` | KILLED (rc=1) |
| 9 | `multiplicity_select99.py` | `except (OSError,ValueError,KeyError,TypeError,RuntimeError,AssertionError) as ex:` -> `except (OSError,KeyError,TypeError,RuntimeError,AssertionError) as ex:` | `test_multiplicity_select_records_missing_worker_exception` | KILLED (rc=1) |
| 10 | `praxis_select100.py` | `except (OSError,ValueError,KeyError,TypeError,RuntimeError,AssertionError) as e:` -> `except (OSError,KeyError,TypeError,RuntimeError,AssertionError) as e:` | `test_praxis_select_records_missing_worker_exception` | KILLED (rc=1) |
| 11 | `multiplicity_worker99.py` | `if a.arm=="compose":` -> `if False:` | `test_multiplicity_worker_compose_and_selected_checkpoint_with_tiny_parent` | KILLED (rc=1) |
| 12 | `praxis_worker100.py` | `step=ck["step"]+step,architecture=arch,` -> `step=ck["step"],architecture=arch,` | `test_praxis_worker_selected_checkpoint_and_resume_with_tiny_parent` | KILLED (rc=1) |
| 13 | `transfer79.py` | `if k>best_key:` -> `if False:` | `test_transfer79_selected_checkpoint_save_reload_with_tiny_warm_model` | KILLED (rc=1) |

## Round 10 work in `a17b8de0e05dd746146ffae956514b7fe4940c85`

| # | File | Exact mutation (old -> new) | Killing test | Result |
|---|---|---|---|---|
| 1 | `balanced.py` | `nonlocal stopped;stopped=True` -> `nonlocal stopped;stopped=False` | `test_balanced_stop_handler_stops_real_training_loop` | KILLED (rc=1) |
| 2 | `balanced.py` | `    train(a)` -> `    pass` | `test_balanced_main_success_runs_real_training` | KILLED (rc=1) |
| 3 | `activity_monitor.py` | `label.config(text='No observations recorded yet. Start the local collector.')` -> `label.config(text='MUTATED')` | `test_activity_window_empty_history_message` | KILLED (rc=1) |
| 4 | `activity_monitor.py` | `if __name__ == '__main__':\n    main()` -> `if __name__ == '__main__':\n    pass` | `test_activity_main_guard_collects_real_history` | KILLED (rc=1) |
| 5 | `develop.py` | `nonlocal stopped; stopped=True` -> `nonlocal stopped; stopped=False` | `test_develop_stop_handler_stops_real_training_loop` | KILLED (rc=1) |
| 6 | `continue78.py` | `best_key=k;best_step=step;best={k:v.detach().clone() for k,v in m.state_dict().items()};save_candidate()` -> `best_key=k;best_step=step;best={k:v.detach().clone() for k,v in m.state_dict().items()};pass` | `test_continue78_selected_checkpoint_save_with_real_evaluation` | KILLED (rc=1) |
| 7 | `context80.py` | `best_key=k;best_step=step;best={k:v.detach().clone() for k,v in m.state_dict().items()};save()` -> `best_key=k;best_step=step;best={k:v.detach().clone() for k,v in m.state_dict().items()};pass` | `test_context80_selected_checkpoint_save_with_real_evaluation` | KILLED (rc=1) |
| 8 | `approve_language88.py` | `    a.out.mkdir(parents=True)` -> `    pass` | `test_approve_language88_packages_real_candidate_and_report` | KILLED (rc=1) |
| 9 | `approve_language88.py` | `    (a.out/"candidate.pt").write_bytes(raw)` -> `    (a.out/"candidate.pt").write_bytes(b"")` | `test_approve_language88_packages_real_candidate_and_report` | KILLED (rc=1) |
| 10 | `approve_language88.py` | `    (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\\n")` -> `    (a.out/"report.json").write_text("{}")` | `test_approve_language88_packages_real_candidate_and_report` | KILLED (rc=1) |
| 11 | `approve_language88.py` | `    (a.out/"SHA256.txt").write_text(report["checkpoint_sha256"]+"\\n")` -> `    (a.out/"SHA256.txt").write_text("wrong\\n")` | `test_approve_language88_packages_real_candidate_and_report` | KILLED (rc=1) |

## Reachable vs remaining missing lines

At `a17b8de`, full-suite coverage was `13140/13446 = 97.7242%`, with 306 missing
statements. The audit explicitly identified `self_evolve97.py:273-281` (9 statements)
as reachable. This change adds `SessionEdgeTests.test_candidates_external_model_branch_uses_fake_subprocess_worker`,
which calls the real `self_evolve97.candidates()` function and replaces only the worker
`subprocess.run` call while keeping real subprocess calls for Git. It covers return code 0
with a patch, missing patch, non-zero return code, empty patch and `OSError`. The new
full-suite run has **1450 tests, all pass, 0 skipped**; line coverage is
**13149/13446 = 97.79116465863454% (97.7912%)**, with **297 missing** statements.
All nine lines `self_evolve97.py:273-281` are now executed and covered.

I checked each of the remaining 297 missing statements block by block against the source
and the existing fixture support. None is proven blocked. They fall into these groups:

| Module | Missing statements | Missing lines (from coverage JSON) | Classification and fixture needed to reach them |
|---|---:|---|---|
| `self_evolve97.py` | 56 | `303-305, 309-315, 317-320, 322-336, 339-352, 354-366` | Reachable with fixture/stub: `cycle()` orchestration. Needs a local Git repo with policy files, a fake Docker runner or stubbed `observe`/`run_probe`, a stubbed/fake worker, and a temporary state database. Not covered in this change. |
| `selfdev_review97.py` | 58 | `22-56, 59-68, 71-79, 85-88` | Reachable with fixture/stub: `build()` cumulative review chain. Needs a local Git repo, evidence/run fixture, and a fake Docker `observe` or stub. Not covered in this change. |
| `self_develop96.py` | 51 | `200-202, 206-214, 218-228, 230-231, 233-237, 240-245, 246-254, 257-262` | Reachable with fixture/stub: `cycle()` orchestration. Needs a local Git repo, fake Docker `sandbox` runner, and fake/stubbed worker output. Not covered in this change. |
| `praxis_repair100.py` | 35 | `32-43, 45-65, 69-70` | Reachable with fixture/stub: `assess()`/`main()`. Needs a fixture repository/source, fake Docker `observe`, and stubbed model loading/generation. Not covered in this change. |
| `selfdev_transfer97.py` | 34 | `26-29, 31-57, 59-61` | Reachable with fixture/stub: `transfer()`. Needs a historical evidence packet, local Git bundles, and fake Docker regression through `selfdev_import97.integrate`/`full_tests`. Not covered in this change. |
| `cognition_proposals97.py` | 28 | `50-61, 63-78` | Reachable with fixture/stub: `assess()`/`main()`. Needs stubbed model generation plus a fixture repo and fake Docker `observe`. Not covered in this change. |
| `selfdev_import97.py` | 21 | `96-116` | Reachable with fixture/stub: `integrate()`. Can reuse the existing `test_selfdev_import97.local_fixture`, real local Git, and fake Docker `full_tests`. Not covered in this change. |
| `selfdev_full_regression97.py` | 14 | `1-5, 9-17` | Reachable with fixture/stub: standalone runner script. Can run with a temporary `profile.txt`, local copies/path of the test modules, and stubbed `os.dup2`/test runner. Not covered in this change. |

**Verified blocked list: 0 statements.** Real Docker, Podman, containerd and Ollama are
not installed in this VM (and `/var/run/docker.sock` is absent), so no test was run against
a real container daemon or real Ollama inference. That limits end-to-end validation of
those external systems, but it does not make these Python statements unreachable: the
same repository already exercises their Git/sandbox style with fake `docker` executables
and local fixtures. The honest split is therefore **9 reachable statements fixed and
covered in this change, 297 reachable-but-uncovered statements requiring additional
fixtures/stubs, and 0 statements proven blocked**. The 297 are not claimed as a blocked
list.

## Round 11 mutation record (45 probes: 23 audited survivors + 22 earlier audit probes)
This section supersedes the earlier round-9 and round-10 mutation tables above.
It records every probe rerun after the round-11 test fixes: the 16 surviving
probes from `0b5816a`, the 13 earlier probes from the same audit, the 7
surviving probes from `a17b8de`, and the 9 earlier probes from that audit.
Reproduce one row by replacing the exact `old` text with the exact `new` text
in `naroth/<file>` exactly once (newlines shown as `\n`), running
`python3 -B -m unittest -q <test>` from `naroth`, and restoring the file.
All 45 probes returned non-zero (mutant killed).

### Round 9 audited survivors (16)
| ID | File:line | Exact mutation (old -> new) | Killing test | Result |
|---|---|---|---|---|
| R9-S01 | `focus.py:47` | `        if c['corpus_sha256']!=digest or c['batch']!=a.batch or c.get('objective')!='completion-v1':raise ValueError('Resume requires same dataset, objective and batch')` -> `        if False:raise ValueError('Resume requires same dataset, objective and batch')` | `test_native_checkpoint_round9.NativeCheckpointTests.test_focus_resume_from_tiny_training_and_signal_stop` | KILLED (rc=1, 2.94s) |
| R9-S02 | `parallel_train75.py:103` | `        m=grow(old);check_identity(old,m)` -> `        m=grow(old)` | `test_native_checkpoint_round9.NativeCheckpointTests.test_parallel_train75_no_warm_grows_tiny_checkpoint` | KILLED (rc=1, 15.11s) |
| R9-S03 | `intelligence.py:59` | `        if c.get('objective')!='composition-v1' or c.get('corpus_sha256')!=d or c.get('batch')!=a.batch:raise ValueError('Incompatible training checkpoint')` -> `        if False:raise ValueError('Incompatible training checkpoint')` | `test_native_checkpoint_round9.NativeCheckpointTests.test_intelligence_resume_signal_and_benchmark_with_tiny_checkpoint` | KILLED (rc=1, 13.64s) |
| R9-S04 | `language_runtime88.py:60` | `    if report.get("checkpoint_sha256")!=expected:raise ValueError("report/checkpoint identity mismatch")` -> `    if False:raise ValueError("report/checkpoint identity mismatch")` | `test_native_checkpoint_round9.NativeCheckpointTests.test_language_runtime_loads_trained_checkpoint_and_replies_neurally` | KILLED (rc=1, 49.85s) |
| R9-S05 | `language_runtime88.py:62` | `    if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError("checkpoint identity mismatch")` -> `    if False:raise ValueError("checkpoint identity mismatch")` | `test_native_checkpoint_round9.NativeCheckpointTests.test_language_runtime_loads_trained_checkpoint_and_replies_neurally` | KILLED (rc=1, 52.45s) |
| R9-S06 | `language_runtime88.py:68` | `    if not isinstance(merges,list) or len(merges)>192 or c["dim"]!=96:raise ValueError("unexpected model shape")` -> `    if False:raise ValueError("unexpected model shape")` | `test_native_checkpoint_round9.NativeCheckpointTests.test_language_runtime_loads_trained_checkpoint_and_replies_neurally` | KILLED (rc=1, 49.95s) |
| R9-S07 | `native_conversation68.py:183` | `    restored,_=native.load(a.out)` -> `    restored=m` | `test_native_checkpoint_round9.NativeCheckpointTests.test_conversation_gate_saves_reloads_tiny_checkpoint_and_checks_replay` | KILLED (rc=1, 7.5s) |
| R9-S08 | `multiplicity_eval99.py:84` | `    else:m.require(d["arms"][d["winner"]]["candidate_sha256"]==d["winner_sha256"],"selected artifact hash")` -> `    else:pass` | `test_native_checkpoint_round9.NativeCheckpointTests.test_multiplicity_eval_selected_nonparent_winner_with_tiny_checkpoint` | KILLED (rc=1, 32.12s) |
| R9-S09 | `multiplicity_eval99.py:94` | `    preferred=d["winner"] if comp["gain_established"] and f1["correct"]>=f0["correct"] and all(f1["groups"][g]>=f0["groups"][g] for g in ("code","dialogue")) else "parent"` -> `    preferred="parent"` | `test_native_checkpoint_round9.NativeCheckpointTests.test_multiplicity_eval_selected_nonparent_winner_with_tiny_checkpoint` | KILLED (rc=1, 28.36s) |
| R9-S10 | `multiplicity_select99.py:49` | `    m.require(choose(partial,base)==("parent","incomplete_matrix"),"incomplete matrix gate")` -> `    pass` | `test_native_checkpoint_round9.NativeCheckpointTests.test_multiplicity_select_records_missing_worker_exception` | KILLED (rc=1, 8.86s) |
| R9-S11 | `praxis_select100.py:45` | `    p.require(choose(partial,base)==("parent","incomplete_matrix"),"missing worker")` -> `    pass` | `test_native_checkpoint_round9.NativeCheckpointTests.test_praxis_select_records_missing_worker_exception` | KILLED (rc=1, 11.41s) |
| R9-S12 | `multiplicity_worker99.py:54` | `            take=m.eligible(metric,base) and m.composite(metric)>best` -> `            take=m.composite(metric)>best` | `test_native_checkpoint_round9.NativeCheckpointTests.test_multiplicity_worker_compose_and_selected_checkpoint_with_tiny_parent` | KILLED (rc=1, 7.19s) |
| R9-S13 | `praxis_worker100.py:25` | `        p.require(c["manifest_sha256"]==mh and c["parent_sha256"]==cfg["parent_sha256"] and c["updates"] in (300,600,900),"resume provenance")` -> `        pass` | `test_native_checkpoint_round9.NativeCheckpointTests.test_praxis_worker_selected_checkpoint_and_resume_with_tiny_parent` | KILLED (rc=1, 95.88s) |
| R9-S14 | `praxis_worker100.py:34` | `           parent_sha256=cfg["parent_sha256"],manifest_sha256=mh,validation_loss=metric["replay_loss"]),q.out/"candidate.pt")` -> `           parent_sha256=cfg["parent_sha256"],manifest_sha256=mh,validation_loss=0.0),q.out/"candidate.pt")` | `test_native_checkpoint_round9.NativeCheckpointTests.test_praxis_worker_selected_checkpoint_and_resume_with_tiny_parent` | KILLED (rc=1, 78.13s) |
| R9-S15 | `praxis_worker100.py:46` | `            score=p.development(net,dv,cd,rv);take=p.eligible(score,base) and (selected==0 or p.rank(score,m.count(net),q.arm)<p.rank(best,m.count(net),q.arm))` -> `            score=p.development(net,dv,cd,rv);take=(selected==0 or p.rank(score,m.count(net),q.arm)<p.rank(best,m.count(net),q.arm))` | `test_native_checkpoint_round9.NativeCheckpointTests.test_praxis_worker_selected_checkpoint_and_resume_with_tiny_parent` | KILLED (rc=1, 78.73s) |
| R9-S16 | `transfer79.py:108` | `            if k>best_key:` -> `            if True:` | `test_native_checkpoint_round9.NativeCheckpointTests.test_transfer79_selected_checkpoint_save_reload_with_tiny_warm_model` | KILLED (rc=1, 34.74s) |

### Round 9 earlier audit probes (13)
| ID | File:line | Exact mutation (old -> new) | Killing test | Result |
|---|---|---|---|---|
| R9-K01 | `focus.py:65` | `        nonlocal stopped;stopped=True` -> `        nonlocal stopped;stopped=False` | `test_native_checkpoint_round9.NativeCheckpointTests.test_focus_resume_from_tiny_training_and_signal_stop` | KILLED (rc=1, 2.92s) |
| R9-K02 | `parallel_train75.py:103` | `        m=grow(old);check_identity(old,m)` -> `        m=old;check_identity(old,m)` | `test_native_checkpoint_round9.NativeCheckpointTests.test_parallel_train75_no_warm_grows_tiny_checkpoint` | KILLED (rc=1, 10.69s) |
| R9-K03 | `intelligence.py:75` | `        nonlocal stopped;stopped=True` -> `        nonlocal stopped;stopped=False` | `test_native_checkpoint_round9.NativeCheckpointTests.test_intelligence_resume_signal_and_benchmark_with_tiny_checkpoint` | KILLED (rc=1, 21.59s) |
| R9-K04a | `dialogue85.py:177` | `    if generate_batch(restored,[p for p,_ in dev[:4]])!=generate_batch(m,[p for p,_ in dev[:4]]):\n        raise ValueError("checkpoint replay mismatch")` -> `    if False:\n        raise ValueError("checkpoint replay mismatch")` | `test_native_checkpoint_round9.NativeCheckpointTests.test_dialogue85_replay_mismatch_after_real_candidate_save` | KILLED (rc=1, 11.81s) |
| R9-K04b | `dialogue85.py:177` | `    if generate_batch(restored,[p for p,_ in dev[:4]])!=generate_batch(m,[p for p,_ in dev[:4]]):\n        raise ValueError("checkpoint replay mismatch")` -> `    if True:\n        raise ValueError("checkpoint replay mismatch")` | `test_native_checkpoint_round9.NativeCheckpointTests.test_dialogue85_replay_mismatch_after_real_candidate_save` | KILLED (rc=1, 11.66s) |
| R9-K05 | `language_runtime88.py:59` | `    if not gate(report):raise ValueError("candidate failed language gate")` -> `    if False:raise ValueError("candidate failed language gate")` | `test_native_checkpoint_round9.NativeCheckpointTests.test_language_runtime_loads_trained_checkpoint_and_replies_neurally` | KILLED (rc=1, 51.84s) |
| R9-K06 | `native_conversation68.py:156` | `        if not torch.isfinite(loss):\n            raise ValueError('non-finite training loss')` -> `        if False:\n            raise ValueError('non-finite training loss')` | `test_native_checkpoint_round9.NativeCheckpointTests.test_conversation_nonfinite_loss_guard_with_tiny_checkpoint` | KILLED (rc=1, 4.63s) |
| R9-K07 | `native_conversation68.py:184` | `    if score(restored,SMOKE)!=candidate['smoke']:` -> `    if True:` | `test_native_checkpoint_round9.NativeCheckpointTests.test_conversation_gate_saves_reloads_tiny_checkpoint_and_checks_replay` | KILLED (rc=1, 7.26s) |
| R9-K08 | `multiplicity_select99.py:40` | `            rows[arm]=dict(status="unavailable",reason=str(ex)[:300])` -> `            raise` | `test_native_checkpoint_round9.NativeCheckpointTests.test_multiplicity_select_records_missing_worker_exception` | KILLED (rc=1, 5.8s) |
| R9-K09 | `praxis_select100.py:39` | `        except (OSError,ValueError,KeyError,TypeError,RuntimeError,AssertionError) as e:rows[arm]=dict(status="unavailable",reason=str(e)[:300])` -> `        except (OSError,ValueError,KeyError,TypeError,RuntimeError,AssertionError) as e:raise` | `test_native_checkpoint_round9.NativeCheckpointTests.test_praxis_select_records_missing_worker_exception` | KILLED (rc=1, 7.55s) |
| R9-K10 | `multiplicity_worker99.py:48` | `        if a.arm=="compose":` -> `        if False:` | `test_native_checkpoint_round9.NativeCheckpointTests.test_multiplicity_worker_compose_and_selected_checkpoint_with_tiny_parent` | KILLED (rc=1, 6.89s) |
| R9-K11 | `multiplicity_worker99.py:41` | `        native.save(dict(config=net.config,model=net.state_dict(),step=ck["step"]+step,validation_loss=metric["replay_loss"],` -> `        native.save(dict(config=net.config,model=net.state_dict(),step=ck["step"]+step,validation_loss=0.0,` | `test_native_checkpoint_round9.NativeCheckpointTests.test_multiplicity_worker_compose_and_selected_checkpoint_with_tiny_parent` | KILLED (rc=1, 13.11s) |
| R9-K12 | `praxis_worker100.py:28` | `        rng.setstate(c["rng"]);torch.set_rng_state(c["torch_rng"]);begin=c["updates"];history=c["history"];selected=c["selected_step"];best=c["selected_metric"]` -> `        rng.setstate(c["rng"]);torch.set_rng_state(c["torch_rng"]);begin=c["updates"];history=c["history"];selected=0;best=c["selected_metric"]` | `test_native_checkpoint_round9.NativeCheckpointTests.test_praxis_worker_selected_checkpoint_and_resume_with_tiny_parent` | KILLED (rc=1, 81.39s) |

### Round 10 audited survivors (7)
| ID | File:line | Exact mutation (old -> new) | Killing test | Result |
|---|---|---|---|---|
| R10-S01 | `approve_language88.py:45` | `    if not gate(report):raise SystemExit("Language gate failed; no deployable package produced.")` -> `    if False:raise SystemExit("Language gate failed; no deployable package produced.")` | `test_residual_round10.ResidualRound10Tests.test_approve_language88_packages_real_candidate_and_report` | KILLED (rc=1, 27.77s) |
| R10-S02 | `approve_language88.py:43` | `                research_gate=passes(results,c),scope="Narrow native dialogue evaluation, not unrestricted conversation")` -> `                research_gate=False,scope="Narrow native dialogue evaluation, not unrestricted conversation")` | `test_residual_round10.ResidualRound10Tests.test_approve_language88_packages_real_candidate_and_report` | KILLED (rc=1, 28.29s) |
| R10-S03 | `continue78.py:69` | `   if k>best_key:` -> `   if True:` | `test_residual_round10.ResidualRound10Tests.test_continue78_selected_checkpoint_save_with_real_evaluation` | KILLED (rc=1, 22.47s) |
| R10-S04 | `continue78.py:40` | ` retained=m["code"]>=base["code"] and m["syntax"]>=base["syntax"] and m["smoke"]>=base["smoke"]` -> ` retained=False` | `test_residual_round10.ResidualRound10Tests.test_continue78_selected_checkpoint_save_with_real_evaluation` | KILLED (rc=1, 22.55s) |
| R10-S05 | `context80.py:116` | `            if k>best_key:` -> `            if True:` | `test_residual_round10.ResidualRound10Tests.test_context80_selected_checkpoint_save_with_real_evaluation` | KILLED (rc=1, 17.18s) |
| R10-S06 | `context80.py:125` | `            "baseline_transfer":baseline_transfer,"transfer":extension,"research_gate":gate,"seconds":time.monotonic()-started,` -> `            "baseline_transfer":baseline_transfer,"transfer":extension,"research_gate":True,"seconds":time.monotonic()-started,` | `test_residual_round10.ResidualRound10Tests.test_context80_selected_checkpoint_save_with_real_evaluation` | KILLED (rc=1, 16.89s) |
| R10-S07 | `context80.py:83` | `    return (o["code"]>=b["code"] and o["syntax"]>=b["syntax"] and o["smoke"]>=b["smoke"],\n            o["trace"]>=b["trace"]-5,r["context"]["correct"],o["trace"],r["fresh_chat"])` -> `    return (False,\n            o["trace"]>=b["trace"]-5,r["context"]["correct"],o["trace"],r["fresh_chat"])` | `test_residual_round10.ResidualRound10Tests.test_context80_selected_checkpoint_save_with_real_evaluation` | KILLED (rc=1, 17.29s) |

### Round 10 earlier audit probes (9)
| ID | File:line | Exact mutation (old -> new) | Killing test | Result |
|---|---|---|---|---|
| R10-K01 | `approve_language88.py:47` | `    (a.out/"candidate.pt").write_bytes(raw)` -> `    (a.out/"candidate.pt").write_bytes(b"")` | `test_residual_round10.ResidualRound10Tests.test_approve_language88_packages_real_candidate_and_report` | KILLED (rc=1, 47.04s) |
| R10-K02 | `approve_language88.py:49` | `    (a.out/"SHA256.txt").write_text(report["checkpoint_sha256"]+"\\n")` -> `    (a.out/"SHA256.txt").write_text("0"*64+"\\n")` | `test_residual_round10.ResidualRound10Tests.test_approve_language88_packages_real_candidate_and_report` | KILLED (rc=1, 43.95s) |
| R10-K03 | `balanced.py:60` | `        nonlocal stopped;stopped=True` -> `        nonlocal stopped;stopped=False` | `test_residual_round10.ResidualRound10Tests.test_balanced_stop_handler_stops_real_training_loop` | KILLED (rc=1, 5.03s) |
| R10-K04 | `balanced.py:74` | `    train(a)` -> `    pass` | `test_residual_round10.ResidualRound10Tests.test_balanced_main_success_runs_real_training` | KILLED (rc=1, 4.38s) |
| R10-K05 | `activity_monitor.py:159` | `                label.config(text='No observations recorded yet. Start the local collector.')` -> `                label.config(text='Changed empty history text.')` | `test_residual_round10.ResidualRound10Tests.test_activity_window_empty_history_message` | KILLED (rc=1, 3.57s) |
| R10-K06 | `activity_monitor.py:182` | `    main()` -> `    pass` | `test_residual_round10.ResidualRound10Tests.test_activity_main_guard_collects_real_history` | KILLED (rc=1, 3.7s) |
| R10-K07 | `develop.py:56` | `        nonlocal stopped; stopped=True` -> `        nonlocal stopped; stopped=False` | `test_residual_round10.ResidualRound10Tests.test_develop_stop_handler_stops_real_training_loop` | KILLED (rc=1, 5.16s) |
| R10-K08 | `continue78.py:70` | `    best_key=k;best_step=step;best={k:v.detach().clone() for k,v in m.state_dict().items()};save_candidate()` -> `    best_key=k;best_step=step;best={k:v.detach().clone() for k,v in m.state_dict().items()}` | `test_residual_round10.ResidualRound10Tests.test_continue78_selected_checkpoint_save_with_real_evaluation` | KILLED (rc=1, 52.1s) |
| R10-K09 | `context80.py:117` | `                best_key=k;best_step=step;best={k:v.detach().clone() for k,v in m.state_dict().items()};save()` -> `                best_key=k;best_step=step;best={k:v.detach().clone() for k,v in m.state_dict().items()}` | `test_residual_round10.ResidualRound10Tests.test_context80_selected_checkpoint_save_with_real_evaluation` | KILLED (rc=1, 49.48s) |

### Round 11 result

- Survivor probes: **23/23 killed** (16 round 9 + 7 round 10).
- Earlier audit probes: **22/22 killed** (13 round 9 + 9 round 10).
- Total: **45/45 killed, 0 survived, 0 timeouts**.

## Round 11 missing-line closure

`naroth/test_workflow_round11.py` adds local Git, temporary evidence packet,
stubbed-sandbox/probe, and stub-model tests for all 297 statements that were
missing at `5300a2ed067e4dbd62fecc47c4e5cd5b241215a8`:

| Module | Previous missing statements | Covering test class/method |
|---|---:|---|
| `self_evolve97.py` (`cycle`) | 56 | `EvolutionCycleTests.test_cycle_verified_candidate_rejected_and_pending_error_paths` |
| `selfdev_review97.py` (`build`) | 58 | `ReviewBuildTests.test_build_reconstitutes_real_local_chain_and_skips_unrelated_folders` |
| `self_develop96.py` (`cycle`) | 51 | `DevelopCycleTests.test_cycle_success_timeout_empty_and_error` |
| `praxis_repair100.py` (`assess`/`main`) | 35 | `RepairAndProposalTests.test_praxis_repair_main_and_invalid_candidate` |
| `selfdev_transfer97.py` (`transfer`) | 34 | `TransferAndImportTests.test_transfer_replays_verified_chain_and_exports_fresh_files` |
| `cognition_proposals97.py` (`assess`/`main`) | 28 | `RepairAndProposalTests.test_cognition_proposals_main_assess_and_invalid` |
| `selfdev_import97.py` (`integrate`) | 21 | `TransferAndImportTests.test_import_integrate_recreates_branch_and_writes_receipt` |
| `selfdev_full_regression97.py` | 14 | `TransferAndImportTests.test_full_regression_probe_script_profiles` |

Focused coverage of `test_workflow_round11.py` executes all 297 previously missing
statements (verified against the `after6.json` missing-line set).

Final full-suite run command (from `naroth`):

```
PYTHONPATH=/tmp/naroth-cov/pylib COVERAGE_FILE=/tmp/naroth-cov/.coverage-after8 \
PYTHONDONTWRITEBYTECODE=1 python3 -m coverage run --source=. --omit="test_*.py,test/*" \
run_full_suite.py
```

Result: **1458 tests, 1458 passed, 0 failed, 0 errors, 0 skipped** (`Ran 1458 tests
in 1803.923s`, `OK`). Coverage: **13445/13446 statements = 99.9926%**, with **1
remaining missing line: `transfer79.py:109`** (the real-ranks selection-save branch
is not entered by the 100-step tiny-warm test; the forced-rank survivors are still
killed as recorded above). All 297 previously missing statements are covered.

## Round 12 mutation record (18 probes: 16 audit survivors + 2 transfer branch probes)

These rows cover the 16 independent survivors in the audit of `5300a2e`,
plus two new transfer79 probes for the real-rank positive-improvement test.
Reproduce each row by replacing the exact `old` text with the exact `new` text
in `naroth/<file>` once, running `python3 -B -m unittest -q <test>` from
`naroth`, and restoring the file. All 18 returned non-zero (mutant killed).

| ID | File:line | Exact mutation (old -> new) | Killing test | Result |
|---|---|---|---|---|
| R12-01 | `first_session.py:89` | `    ok = checks['models_passed']==checks['models_total'] and checks['repairs_passed']==checks['repairs_total'] and checks['comprehension_passed']` -> `    ok = checks['models_passed']==checks['models_total'] and checks['comprehension_passed']` | `test_backlog_round8.SessionEdgeTests.test_first_session_collect_captures_comprehension_error` | KILLED (rc=1, 1.79s) |
| R12-02 | `selfdev_behavior97.py:14` | `type(value) is str and len(value)<=128` -> `type(value) is str and len(value)<=1` | `test_backlog_round8.SelfdevScriptTests.test_behavior_worker_reports_valid_and_rejects_invalid_observation` | KILLED (rc=1, 1.96s) |
| R12-03 | `selfdev_behavior97.py:14` | `type(value) is dict and len(value)<=8` -> `type(value) is dict and len(value)<=1` | `test_backlog_round8.SelfdevScriptTests.test_behavior_worker_reports_valid_and_rejects_invalid_observation` | KILLED (rc=1, 2.07s) |
| R12-04 | `selfdev_behavior97.py:14` | `value is None or ` -> `` | `test_backlog_round8.SelfdevScriptTests.test_behavior_worker_reports_valid_and_rejects_invalid_observation` | KILLED (rc=1, 2.24s) |
| R12-05 | `selfdev_harness97.py:22` | `        self.assertTrue(result.wasSuccessful())` -> `        pass` | `test_backlog_round8.SelfdevScriptTests.test_harness_runs_cases_and_prints_receipt` | KILLED (rc=1, 1.8s) |
| R12-06 | `selfdev_harness97.py:25` | `self.run_group("test_build_report49",("test_snapshot_and_publish",))` -> `self.run_group("test_build_report49")` | `test_backlog_round8.SelfdevScriptTests.test_harness_runs_cases_and_prints_receipt` | KILLED (rc=1, 2.14s) |
| R12-07 | `run_full_suite.py:46` | `    return 0 if result.wasSuccessful() else 1` -> `    return 0` | `test_backlog_round8.SuiteRunnerTests.test_main_success_inserts_root_and_prints_summary` | KILLED (rc=1, 1.74s) |
| R12-08 | `run_full_suite.py:38` | `    failed = len(result.failures)` -> `    failed = 0` | `test_backlog_round8.SuiteRunnerTests.test_main_success_inserts_root_and_prints_summary` | KILLED (rc=1, 1.86s) |
| R12-09 | `local_verification66.py:23` | `len(body) <= LIMIT` -> `len(body) < LIMIT` | `test_backlog_round8.LocalVerificationEntryTests.test_script_entrypoint_writes_verification_report` | KILLED (rc=1, 1.99s) |
| R12-10 | `verification_demo20.py:25` | `'reduction_percent':100*(1-focused/coarse)` -> `'reduction_percent':0` | `test_backlog_round8.LocalScriptEdgeTests.test_verification_demo20_entrypoint_redirects_report` | KILLED (rc=1, 14.58s) |
| R12-11 | `verification_demo20.py:25` | `'total_unique_top_level_symbols':all_symbols` -> `'total_unique_top_level_symbols':0` | `test_backlog_round8.LocalScriptEdgeTests.test_verification_demo20_entrypoint_redirects_report` | KILLED (rc=1, 15.15s) |
| R12-12 | `speed_benchmark11.py:36` | `functions_per_file=80` -> `functions_per_file=1` | `test_backlog_round8.LocalScriptEdgeTests.test_benchmark_and_speed_storage_entrypoints` | KILLED (rc=1, 5.65s) |
| R12-13 | `refinement_benchmark.py:27` | `'historical_checkpoint_count':len(workflow.show(db,wid)['events'])` -> `'historical_checkpoint_count':0` | `test_backlog_round8.LocalScriptEdgeTests.test_refinement_benchmark_entrypoint` | KILLED (rc=1, 1.92s) |
| R12-14 | `topic_benchmark.py:19` | `references=sum(r['status']=='experimental_suggestion' for r in rows)` -> `references=len(rows)` | `test_backlog_round8.SelfdevScriptTests.test_topic_benchmark_entrypoint_uses_small_real_fixture` | KILLED (rc=1, 2.15s) |
| R12-15 | `candidate_demo25.py:36` | `throughput_change_percent=100*(old_t/new_t-1)` -> `throughput_change_percent=0` | `test_backlog_round8.SelfdevScriptTests.test_candidate_demo25_entrypoint_compares_old_and_new_memory` | KILLED (rc=1, 8.02s) |
| R12-16 | `self_evolve97.py:274` | `            work=Path(tmp)/"work";d.make_clone(base,work)` -> `            work=Path(tmp)/"work"` | `test_backlog_round8.SessionEdgeTests.test_candidates_external_model_branch_uses_fake_subprocess_worker` | KILLED (rc=1, 3.92s) |
| R12-17 | `transfer79.py:109` | `best_key=k;selected=step;best={k:v.detach().clone() for k,v in m.state_dict().items()};save()` -> `best_key=k;selected=step;best={k:v.detach().clone() for k,v in m.state_dict().items()}` | `test_native_checkpoint_round9.NativeCheckpointTests.test_transfer79_selected_checkpoint_save_reload_with_tiny_warm_model` | KILLED (rc=1, 79.61s) |
| R12-18 | `transfer79.py:108` | `            if k>best_key:` -> `            if True:` | `test_native_checkpoint_round9.NativeCheckpointTests.test_transfer79_selected_checkpoint_save_reload_with_tiny_warm_model` | KILLED (rc=1, 86.62s) |

### Round 12 result

- Worker 7 audit survivors: **16/16 killed**.
- New transfer branch probes: **2/2 killed**.
- Total: **18/18 killed, 0 survived, 0 timeouts**.

### `transfer79.py:109` closure

The transfer test now uses the real `seed/composition-latest.pt` checkpoint,
`--mode retain --steps 600`. Its three real rank calls are
`(True, True, 0, 0, 0, 0)`, `(True, True, 0, 2, 0, 0)` and
`(True, True, 0, 2, 0, 0)` at baseline, step 500 and step 600. Step 500 is a
real improvement and selects/saves the candidate; step 600 does not improve.
Focused coverage for this test is **102/102 statements = 100%** in
`transfer79.py` (line 109 covered).

### Round 12 final full-suite run

Command (from `naroth`):

```
PYTHONPATH=/tmp/naroth-cov/pylib COVERAGE_FILE=/tmp/naroth-cov/.coverage-after12 PYTHONDONTWRITEBYTECODE=1 python3 -m coverage run --source=. --omit="test_*.py,test/*" run_full_suite.py
```

Result: `Ran 1458 tests in 1779.394s`, `OK`, and
`Summary: total=1458 passed=1458 failed=0 errors=0 skipped=0 time=1780.51s`.

Coverage: **13446/13446 statements = 100.0000%, 0 missing lines** (every
module at 100%; `transfer79.py` 102/102). The previous single missing line
`transfer79.py:109` is now covered by the real-rank positive-improvement test.
