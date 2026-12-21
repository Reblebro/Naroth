# Laptop coding CLI generalization probe

Date: 2026-12-18
Branch: `work/laptop-coding-cli`
Fixture: disposable copy of the real Naroth checkout via `git archive HEAD` plus `git init`, fixture commit `33d866c4eef96e5e56e4ed3c804163e63c779036` in `/tmp/naroth-gen-probe`. No tracked file in the workspace was used as a mutable probe target.

The 36-prompt probe in `collaboration/laptop-coding-cli-real-probe.md` was not edited. This probe is a separate set of 30 prompts on Naroth modules not covered by that set: `acorn.py`, `selfdev.py`, `selfdev_review97.py`, `selfdev_supervisor97.py`, `voice.py`, `theme.py`, `repo.py`, `config.py`, `levels.py`, `full_access.py`, and `runner.py`.

## Method

Each case injected a small defect into one real Naroth function in the disposable repo and added a failing regression test. The baseline failing test was confirmed before running the planner. The workspace CLI ran:

```bash
PYTHONDONTWRITEBYTECODE=1 ./bin/naroth run --repo /tmp/naroth-gen-probe \
  --task "<prompt>" --level Smart --allow-tests --plain --json
```

A case counts as fixed when the result is `passed` and its diff is semantically correct, an honest abstain when the planner returns `planner_failed` with no change, and a wrong edit when the result is `passed` with an incorrect diff or any unsupported edit. Runtime state was reset between cases.

## Results

Baseline current planner at the start of this job:

- 12 fixed correctly
- 17 honest abstains
- 1 wrong edit: G24 (passed its single test, but changed the wrong behavior)

After the bounded fixes in this job:

- 13 fixed correctly
- 17 honest abstains
- 0 wrong edits

| ID | Target | Prompt | Baseline | Final |
| --- | --- | --- | --- | --- |
| G01 | `naroth/naroth_cli/theme.py` | Fix the default value of limit in theme._clip_visible to 96. | fixed (default-value) | fixed (default-value) |
| G02 | `naroth/naroth_cli/repo.py` | Fix the default value of create in repo.safe_path to False. | fixed (default-value) | fixed (default-value) |
| G03 | `naroth/naroth_cli/config.py` | Fix the default value of edit_budget in config.load_task_plan to MAX_EDITS. | fixed (default-value) | fixed (default-value) |
| G04 | `naroth/acorn.py` | Fix acorn.declaration; missing or ambiguous declarations should raise ValueError. | abstain (mixed raise types) | fixed (exception-type) |
| G05 | `naroth/acorn.py` | Fix acorn.signature; missing or decorated declarations should raise ValueError. | fixed (exception-type) | fixed (exception-type) |
| G06 | `naroth/acorn.py` | Fix acorn.learn; blank provenance should raise ValueError. | fixed (exception-type) | fixed (exception-type) |
| G07 | `naroth/naroth_cli/repo.py` | Fix repo.read_text; binary files should raise ValueError. | fixed (exception-type) | fixed (exception-type) |
| G08 | `naroth/naroth_cli/repo.py` | Fix repo.write_atomic; non-text content should raise ValueError. | fixed (exception-type) | fixed (exception-type) |
| G09 | `naroth/naroth_cli/repo.py` | Fix repo.safe_path; invalid paths should raise ValueError. | fixed (exception-type) | fixed (exception-type) |
| G10 | `naroth/naroth_cli/levels.py` | Fix levels.get_level; unknown level names should raise CliError. | fixed (exception-type) | fixed (exception-type) |
| G11 | `naroth/naroth_cli/full_access.py` | Fix full_access.resolve_external_path; invalid or protected paths should raise ValueError. | fixed (exception-type) | fixed (exception-type) |
| G12 | `naroth/selfdev_review97.py` | Fix selfdev_review97.require; false values should raise ValueError. | fixed (exception-type) | fixed (exception-type) |
| G13 | `naroth/acorn.py` | Fix the off-by-one minimum parameter count in acorn.declaration. | honest abstain | honest abstain |
| G14 | `naroth/naroth_cli/theme.py` | Fix the off-by-one boundary in theme._clip_visible. | honest abstain | honest abstain |
| G15 | `naroth/naroth_cli/levels.py` | Fix the off-by-one timeout cap boundary in levels.resolve_budgets. | honest abstain | honest abstain |
| G16 | `naroth/acorn.py` | Fix acorn.canonical so it returns compact JSON with sorted keys. | honest abstain | honest abstain |
| G17 | `naroth/acorn.py` | Fix acorn.digest so it returns the SHA-256 hex digest. | honest abstain | honest abstain |
| G18 | `naroth/naroth_cli/repo.py` | Fix repo.has_protected_path; .env.local should count as protected. | honest abstain | honest abstain |
| G19 | `naroth/naroth_cli/voice.py` | Fix voice.classify_small_talk; it is missing the farewell category. | honest abstain | honest abstain |
| G20 | `naroth/naroth_cli/theme.py` | Fix theme._pad_visible; its text and width arguments are reversed. | honest abstain | honest abstain |
| G21 | `naroth/naroth_cli/theme.py` | Fix theme._visible_len so ANSI escape codes are ignored. | honest abstain | honest abstain |
| G22 | `naroth/naroth_cli/voice.py` | Fix voice._normalize; it should remove trailing emoticons. | honest abstain | honest abstain |
| G23 | `naroth/naroth_cli/voice.py` | Fix voice.candidate_target_name; it should strip leading context and return the target name. | honest abstain | honest abstain |
| G24 | `naroth/naroth_cli/theme.py` | Fix theme._display_width so wide characters count as two cells. | wrong edit (example-repair) | honest abstain |
| G25 | `naroth/naroth_cli/theme.py` | Fix theme.step_marker; Simple should use the dot marker. | honest abstain | honest abstain |
| G26 | `naroth/naroth_cli/theme.py` | Fix theme.render_prompt so it includes the level name. | honest abstain | honest abstain |
| G27 | `naroth/naroth_cli/runner.py` | Fix runner._parse_unittest_output; skipped tests must not count as passed. | honest abstain | honest abstain |
| G28 | `naroth/acorn.py` | Fix acorn.canonical; json is not imported. | fixed (missing-import) | fixed (missing-import) |
| G29 | `naroth/selfdev_supervisor97.py` | Fix selfdev_supervisor97.day so it formats dates with hyphens. | honest abstain | honest abstain |
| G30 | `naroth/selfdev_review97.py` | Fix selfdev_review97.oid; uppercase hex should be rejected. | honest abstain | honest abstain |

## Wrong edit found and fixed

### G24: `naroth/naroth_cli/theme.py:131`

- Target function: `_display_width` at `naroth/naroth_cli/theme.py:130`.
- Injected defect at line 131: `return len(text)` instead of `return sum(_char_width(char) for char in text)`.
- Test fixture had one example: `theme._display_width("界") == 2`.
- Baseline planner strategy `example-repair` changed line 131 to `return len(text) + 1`. That passed the single example but broke ASCII widths, so it was a wrong edit.
- Fix: wrap-whole-expression `+1`/`-1` candidates now require at least two distinct examples with at least two distinct expected values. A single example cannot distinguish a real wrap from a guessed offset.
- Final result: `planner_failed`, no changed files, source unchanged.

## Fixes, regression tests, and mutations

1. Single-example wrap gating (`naroth/naroth_cli/native_planner.py`).
   - Regression test: `test_generalization_probe_single_example_does_not_guess_width_offset` asserts `planner_failed`, empty diff, unchanged source, and no guessed `+1`.
   - Mutation check: forcing `allow_wrap_offsets = True` makes the focused test fail.
2. Mixed raise-type repair (`naroth/naroth_cli/native_planner.py`).
   - When the desired exception type is already present among multiple raises, only the mismatched raise types are changed; when it is absent, mixed raises still refuse honestly.
   - Regression test: `test_generalization_probe_mixed_raise_repair_requires_desired_type_present` checks the repair and the refusal case.
   - Mutation check: blocking all mixed-raise repairs makes the focused test fail.
3. Auto-scanned repo without `.naroth.json` (`naroth/naroth_cli/config.py`, `chat.py`, `core.py`).
   - Auto-picked repos without `.naroth.json` use a validated built-in default test command without creating config: Naroth's exact test list when the Naroth test layout is present, otherwise `python3 -B -m unittest discover -q`.
   - Explicit/current-directory repos without `.naroth.json` still show `needs-config`, and no config file is written.
   - Regression tests: `test_auto_scanned_repo_without_config_uses_default_and_runs_task` and `test_implicit_config_uses_naroth_test_list_only_for_naroth_layout`.
   - Mutation check: disabling the auto-scan fallback makes the focused integration test fail.

## Honest abstains and reasons

| ID | Reason |
| --- | --- |
| G13 | Target body outside bounded function grammar; no safe candidate. |
| G14 | Target body outside bounded function grammar; no safe candidate. |
| G15 | `resolve_budgets` is not a supported simple function. |
| G16 | No safe candidate expression matched the examples; no supported list wording; no simple two-argument fallback. |
| G17 | No safe candidate expression matched the examples; no supported list wording; no simple two-argument fallback. |
| G18 | Target body outside bounded function grammar; no safe candidate. |
| G19 | Loop body outside bounded function grammar; no safe candidate. |
| G20 | Argument candidate failed bounded validation. |
| G21 | No safe candidate matched; regex/helper validation outside bounded grammar. |
| G22 | Target body outside bounded function grammar; no safe candidate. |
| G23 | Target body outside bounded function grammar; no safe candidate. |
| G24 | Single example cannot safely determine the expression; no safe candidate (fixed from wrong edit to honest abstain). |
| G25 | No gathered examples available to verify the mapping entry. |
| G26 | `render_prompt` is not a supported simple function. |
| G27 | No gathered examples available to verify the parser behavior. |
| G29 | No safe candidate matched the examples; no supported list wording; no simple two-argument fallback. |
| G30 | No supported list wording; no simple two-argument fallback. |

## Re-analysis at base commit `893701ff1f2d8fb1e20eea7b6637df271f5f973d`

- G13-G17, G19-G24, G29: one or zero gathered examples; the target expressions use
  library helpers (`json`, `hashlib`, regex, `datetime`), coordinated multi-node
  reversals, or unsupported multi-branch bodies. One example cannot pin a safe
  edit, so they stay abstain.
- G18 (`has_protected_path`) and G30 (`oid`): two gathered examples, but G18
  needs a helper-call replacement (`_protected_part(part)`) inside a generator
  and G30 needs regex-pattern narrowing; neither is pinned by the bounded
  expression gate, so both stay abstain.
- G25-G27: no direct equality call examples are gathered (loop-variable mapping,
  `assertIn` only, or indexed call result), so there is nothing to verify.
- The next family chosen was the bounded simple while-loop return shape
  (`collaboration/laptop-coding-cli-while-loop-probe.md`); it adds structural
  zero/nonzero coverage and boundary-neighbor proofs without changing this
  probe's `13 fixed / 17 abstain / 0 fail` result.

## Laptop paths

- `./bin/naroth --help` exits 0.
- `./bin/Naroth --help` exits 0 and prints the same usage.
- Existing launcher regression test `test_chat_launchers_both_names_help_and_chat_alias` passes.
- A toy repo with no `.naroth.json` under the auto-scan home was picked automatically, showed `STATE ready`, ran the task with `python3 -B -m unittest discover -q`, passed, and still had no `.naroth.json` afterward.
- A repo selected from the current directory with no `.naroth.json` still shows `STATE needs-config` and runs no task.

## Verification

Final checks on this job:

- Full CLI suite: `cd naroth && PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -q tests.test_naroth_cli` -> 195 tests, OK.
- Self-test: `PYTHONDONTWRITEBYTECODE=1 ./bin/naroth self-test` -> `NAROTH SELF-TEST PASSED`, exit 0.
- 55-case audit from commit `3ff97e0b50cf7df5170fd4916963bca9981d3edf` -> `SUMMARY: 0 PASS (hole still present), 55 FIXED (hole closed), 0 ERROR`, exit 0.
- Original 36-prompt probe rerun on the disposable `/tmp/naroth-real-probe` fixture cases -> 36 fixed, 0 honest abstain, 0 fail.
- New 30-prompt probe -> 13 fixed, 17 honest abstain, 0 wrong edits.
- Launchers `./bin/naroth --help` and `./bin/Naroth --help` -> both exit 0.
- Mutation checks: all 3 focused mutations failed their tests and were restored.
