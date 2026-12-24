# Laptop CLI batch 28 audit — `3f04622`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/laptop-coding-cli` was not edited or pushed. Review used a detached worktree at the exact commit; disposable repositories were created for the holdout.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/laptop-coding-cli` |
| Exact audited commit | `3f04622d3bb0d101dc5b28f28d0f263f759b452e` |
| Parent | `00d5c86afacd706a028282752eec8a82738bdd7d` (batch 27) |
| Subject | `Add /init project instruction file with launch context and overwrite prompt` |
| Diff | 5 files, +831 / -6 (`collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/chat.py`, `naroth/naroth_cli/init_generator.py`, `naroth/naroth_cli/voice.py`, `naroth/tests/test_naroth_cli.py`) |
| Verdict | **PASS** — `/init` writes a short `NAROTH.md`, refuses overwrite on no, overwrites on yes, loads it at launch, keeps absent status/startup unchanged, lists `/init` in all five levels, and leaves source files and HEAD unchanged |

## Holdout and results

The independent holdout was written before opening the target, using the parent at `00d5c86` as the baseline. Its first version expected an explicit "absent" instruction line in `/status`. The target documentation says absent startup and status are unchanged, so the holdout was corrected to check that no instruction line appears when `NAROTH.md` is absent, while keeping the no-source-change assertion.

| Case | Target | Parent baseline |
| --- | --- | --- |
| `B28_01_init_write_status_absent` | PASS | FAIL (`/init` unknown) |
| `B28_02_help_status_all_levels` | PASS | PASS (absent behavior is unchanged from parent) |
| `B28_03_overwrite_no_and_yes` | PASS | FAIL (no file written) |
| `B28_04_instruction_loaded_at_launch` | PASS | FAIL (no file written) |
| Summary | 4/4 PASS | 1/4 PASS, 3 FAIL |

Observed target behavior:

- `/init` creates exactly one new file, `NAROTH.md`, at the repository root. It has fewer than 40 lines (maximum generated length is 39 lines), four headings (`## What this project is`, `## Entry points`, `## How to run the tests`, `## Conventions`), the configured test command, and repository context. Existing source files (`calc.py`, `test_calc.py`, `.naroth.json`) and HEAD are unchanged; only `NAROTH.md` is added.
- When `NAROTH.md` is absent, `/status` keeps its normal `level: <level>` content and prints no `instruction:` / `loaded as session context` line. `/help` lists `/init` and absent `/status` stays unchanged in all five levels (`Simple`, `Smart`, `Super`, `Ultra`, `MAX`).
- Running `/init` on an existing 61-line file with a marker asks a question containing `overwrite`/`exists`; answering `no` leaves the file bytes and marker untouched. Answering `yes` replaces the file, removes the old marker, keeps fewer than 40 lines with the four headings, and leaves source files and HEAD unchanged.
- Launching with a custom 3-line `NAROTH.md` loads it read-only and prints `instruction: NAROTH.md loaded as session context (3 lines)` with the custom content intact; the launch does not change the instruction file or source files.

## Checks run

- `python3 -B audit_holdouts/laptop_cli_batch28_holdout.py --checkout .audit-cli28`: **cases=4 pass=4 fail=0**, exit `0`.
- Same holdout against the parent worktree `00d5c86`: **cases=4 pass=1 fail=3**, exit `1` (the expected baseline gap).
- Five focused new tests in `tests.test_naroth_cli`: **5 tests OK in 0.814 s**, exit `0` (write/all levels, shape detection/missing items, overwrite refusal no/empty/EOF all levels, overwrite yes all levels, launch loading and absent no-change).
- Full `python3 -B -m unittest -q tests.test_naroth_cli`: **286 tests OK in 383.726 s**, exit `0`.
- `./bin/naroth self-test` in the target worktree: **PASS**, exit `0`.
- `python3 -B -m py_compile naroth_cli/chat.py naroth_cli/init_generator.py naroth_cli/voice.py`: exit `0`.
- `git diff --check HEAD^ HEAD`: OK.
- Target worktree was not edited by the audit; disposable repositories lived under `/tmp`.

## Not rerun / could not verify

- The full Naroth repository test suite was not rerun; only the CLI test module, focused tests, self-test, and independent holdout were run.
- Real interactive TTY/readline behavior, ANSI/color panels, and laptop timing were not tested; the holdout used `--plain` with piped stdin.
- The independent holdout checked overwrite refusal with `no` and overwrite with `yes` in `Smart` level; target focused tests cover `no`, empty, EOF, other answers, and `y`/`yes` in all five levels, and those target tests passed.
- Large real repositories, the 500-entry/4-depth scanning caps, and unusual file encodings or symlinks were not independently stressed beyond the target's own tests; no browser or deployment was tested.
- No target-branch edit, merge, or push was done.
