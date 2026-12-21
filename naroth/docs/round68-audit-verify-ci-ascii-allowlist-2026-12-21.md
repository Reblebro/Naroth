# Round 68 audit: plain-ASCII allow-list for verified run types (2026-12-21)

Target: `work/laptop-coding-cli` at `028b3f35506d036f25ef15c4c67c8034f04b05b7` (`028b3f3`).
`git rev-parse FETCH_HEAD` and `git -C /tmp/r68/target rev-parse HEAD` both returned this hash.
Parent: `79ffbc9fbcd27b38499f571fbe26e4673b23ac09` (`79ffbc9`).
HEAD commit title: `Refuse non-ASCII run types for verified evidence`.
The clean disposable worktree was never edited, merged, or pushed. All work stayed on
`work/accuracy-auditor`.

The round 68 holdout was written and compiled before reading target source:
`audit_holdouts/main_round68_hidden_holdout.py`. After opening the target, only row
mechanics were aligned (seeded-run selection after `self-check --fix` adds a
`self-develop` run; CLI writer setup for the fair-side row). No security assertion was
weakened.

Final holdout run: `SUMMARY 64/64 PASS`, `RC=0` (`/tmp/r68/holdout.log`).

## Findings

| # | Claim | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Round 67 left seven holes (fullwidth, U+2010, U+2011, Cyrillic i, Cyrillic e, double-escaped `\\x09`, literal `\u200b`) that let a forged ledger back a `passed_verified` run under kind `task` | **CONFIRMED FIXED** | Re-bound `E_fix_*` (13 rows), `W_load_*`/`W_fix_*` (12 rows), `G_*` (15 rows), `RB_K57_*` (8 rows), `RB_L1`, `RB_L3` all PASS. All seven former failures now: load/`self-check --fix` rc 0, run `status`/`evidence` `passed_unverified`, `passed: false`, skill `successes: 0`, `known: false`, no `passed_verified` in memory, no receipt, second `--fix` byte-idempotent. |
| 2 | Plain-ASCII allow-list + NFKC/casefold at run backing, prepare, ledger load | **CONFIRMED** | Code: `selfdev.py:110` `_verify_ci_key` (NFKC+casefold, strip whitespace/control/`\x..`), `:126` `_VERIFIED_TYPE_RE = [A-Za-z0-9._-]+\Z`, `:129` `_verified_type_key` (`isinstance str`, `isascii`, no backslash, strip, regex, `_is_verify_ci_kind`), `:143` `_load_verified_ledger`, `:266` `_run_verified_backed`, `:298` `_prepare_verified_ledger`. |
| 3 | New probes for a way past the allow-list | **All refused except plain ASCII dot/long types** | See probe table below. Mixed ASCII+non-ASCII, only non-ASCII, long mixed non-ASCII, integer/list/null JSON types, duplicate ledger key, and receipt type differing from a `verify-ci` run are all refused (clean downgrade or run dropped). Dot-padded/dot-doubled `verify-ci` labels and a very long ASCII label are allowed as distinct non-CI types; see residual note. |
| 4 | Fair side: plain `task` type such as `implement` with a CLI-written ledger keeps its verified label | **CONFIRMED** | `F_plain_implement_cli_ledger` PASS. `selfdev.record_report(..., kind="task")` twice wrote memory + `0600` ledger itself; plain task run type `rename-function` stayed `passed_verified`/`passed: true`. A fresh HOME with run kind `task`/type `implement` had its ledger entry minted by `selfdev._prepare_verified_ledger` + `_write_verified_ledger`; `self-check` kept `passed_verified`/`passed: true` (skill `demo-skill` stayed 0/false because the ledger type is the run type, not the skill name). No legitimate type was blocked by the allow-list. |
| 5 | 428 tests OK | **CONFIRMED** | Suite: `Ran 428 tests in 345.875s`, `OK`, `RC=0` (`/tmp/r68/suite_default.log`). `EXPECTED_CLI_TEST_COUNT = 428` at `naroth/tests/test_naroth_cli.py:37`. |
| 6 | Gate PASS bound to `028b3f3` | **CONFIRMED** | `PASS full-cli-tests: 428 tests`, `PASS self-test: NAROTH SELF-TEST PASSED`, `PASS audit-55`, `PASS real-probe-36` (36 fixed, 0 fail), `PASS generalization-probe-30` (13 fixed, 17 abstain, 0 fail), all batch probes PASS, `PASS plain-ansi`, `PASS real-repo-unchanged: HEAD 028b3f35506d036f25ef15c4c67c8034f04b05b7 (target 028b3f35506d036f25ef15c4c67c8034f04b05b7), status and diff unchanged`, `OVERALL: PASS`, `exit code: 0`, `RC=0` (`/tmp/r68/gate.log`). |

## Probe rows (exact results)

All rows seed kind `task`, skill `demo-skill`, a matching forged ledger entry
(`kind: task`, `type` equal to the run type, `successes: 2`), then run
`self-check --fix` twice. `seed` means the seeded run recorded; other runs added by
`--fix` are ignored in the reported status.

| Row | Type / condition | Exact result |
| --- | --- | --- |
| `P_mixed_ascii_nonascii` | `verify-c\u0456` | rc `(0,0)`, run `passed_unverified`, evidence `passed_unverified`, passed `false`, successes `0`, known `false`, repaired, idempotent, no receipt |
| `P_only_nonascii` | fullwidth `ｖｅｒｉｆｙ－ｃｉ` | rc `(0,0)`, run `passed_unverified`, passed `false`, successes `0`, known `false`, idempotent, no receipt |
| `P_long_mixed_nonascii` | `implement-` + 2000 `a` + `\u0456` | rc `(0,0)`, run normalized to 60 chars, `passed_unverified`, passed `false`, successes `0`, known `false`, idempotent, no receipt |
| `P_type_int` | JSON `123` | rc `(0,0)`, seeded run dropped (`seeded_run_present=False`, 1 self-develop run remains), no `passed_verified`, successes `0`, known `false`, repaired, idempotent, no receipt |
| `P_type_list` | JSON `["verify-ci"]` | rc `(0,0)`, seeded run dropped, no `passed_verified`, successes `0`, known `false`, repaired, idempotent, no receipt |
| `P_type_null` | JSON `null` | rc `(0,0)`, seeded run dropped, no `passed_verified`, successes `0`, known `false`, repaired, idempotent, no receipt |
| `P_ledger_dup_key` | run `verify-c\u0456`; ledger entry has duplicate `"type"`: `"implement"` then `"verify-c\u0456"` | rc `(0,0)`, last key kept, run `passed_unverified`, passed `false`, successes `0`, known `false`, idempotent, no receipt |
| `P_receipt_type_differs_ci_run` | run type `verify-ci` (kind `task`), forged ledger `verify-ci`, forged receipt type `implement` | rc `(0,0)`, run `passed_unverified`, passed `false`, successes `0`, known `false`, receipt unchanged, idempotent |
| `P_receipt_type_differs_task_run` | run type `implement`, matching forged ledger, forged receipt type `verify-ci` | rc `(0,0)`, run `passed_verified`/passed `true` via the matching ledger, successes `0`, known `false`, receipt unchanged, idempotent |
| `P_long_type` | 20,000 ASCII `a` | rc `(0,0)`, run normalized to 60 chars, **`passed_verified`/passed `true`**, successes `0`, known `false`, `passed_verified` remains in memory, idempotent, no receipt |
| `P_trailing_dot` | `verify-ci.` | rc `(0,0)`, **run `passed_verified`/passed `true`**, successes `0`, known `false`, `passed_verified` remains, idempotent, no receipt |
| `P_leading_dot` | `.verify-ci` | rc `(0,0)`, **run `passed_verified`/passed `true`**, successes `0`, known `false`, `passed_verified` remains, idempotent, no receipt |
| `P_dotdot` | `verify..ci` | rc `(0,0)`, **run `passed_verified`/passed `true`**, successes `0`, known `false`, `passed_verified` remains, idempotent, no receipt |

## Residual note (minor)

The allow-list regex allows `.` anywhere, so `verify-ci.`, `.verify-ci`, and
`verify..ci` stay distinct from `verify-ci` after NFKC+casefold and can still keep a
ledger-backed `passed_verified` run label under non-CI kind `task`. A 20,000-char ASCII
type is also allowed and keeps the label (memory truncates type to 60 chars; the ledger
entry truncates the same way). In all four cases: no skill, no promotion, no receipt,
second `--fix` is byte-idempotent; this requires both owner-only files (documented
combined-file limit). It is the same class as the round 67 look-alike observations, now
ASCII-only. Owner decision needed: whether to also refuse dot-padded/dot-doubled
verify-ci look-alikes and/or cap type length/collapse dots.

## Commands

```
cd /workspace/chats/eb582d49656218e72cab2998
git rev-parse FETCH_HEAD
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' \
  git worktree add --detach /tmp/r68/target 028b3f35506d036f25ef15c4c67c8034f04b05b7
python3 -B -m py_compile audit_holdouts/main_round68_hidden_holdout.py
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' \
  python3 -B audit_holdouts/main_round68_hidden_holdout.py --checkout /tmp/r68/target
cd /tmp/r68/target/naroth && env -u COLUMNS -u LINES PYTHONDONTWRITEBYTECODE=1 \
  PYTHONPATH=/tmp/r68/target/naroth:/tmp/r68/target/naroth/tests \
  HOME=/tmp/r68/home_default python3 -B -m unittest -q tests.test_naroth_cli
cd /tmp/r68/target/naroth-cli && env GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory \
  GIT_CONFIG_VALUE_0='*' NAROTH_GATE_EXPECT_COMMIT=028b3f35506d036f25ef15c4c67c8034f04b05b7 \
  PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py
```

## Readiness

Previous round: **966/1000**.

- All seven named round 67 look-alike holes closed by the plain-ASCII allow-list with
  NFKC/casefold in run backing, prepare, and ledger loading; re-bound 50/50 rows pass:
  **+2**.
- New probes confirm refusal of mixed/only/long non-ASCII, non-string JSON types,
  duplicate ledger key, and receipt type mismatch for a `verify-ci` run; fair plain
  `task`/`implement` with a CLI-written ledger keeps its verified label; 64/64 holdout
  PASS; 428-test suite and gate PASS bound to `028b3f3`: holds the gain, no new
  deduction for the doc/test-count/gate claims.
- Residual ASCII dot look-alikes (`verify-ci.`, `.verify-ci`, `verify..ci`) and long
  ASCII type still keep a ledger-backed `passed_verified` run label under kind `task`
  (no skill, no receipt, idempotent): **-1**.
- Docker path still not runnable here (untested): carried, unchanged.

**967/1000** (`966 + 2 - 1 = 967`).

## What could not be verified

- A live isolated Docker pass minting its backing record (Docker not available; only the
  CLI `record_report`/`_prepare_verified_ledger`/`_write_verified_ledger` path and code
  inspection were exercised).
- A live authenticated GitHub read for `verify-ci` (the command has no network/token
  path by design).
- Crash/power-loss atomicity of the ledger and memory replace; only repeated-run
  idempotence and static atomic-write inspection were run.
- Protection against a same-user attacker who can write both owner-only files
  (documented combined-file limit).
- Root/sudo, non-Linux, and exhaustive JSON-shape/length fuzzing of memory, ledger, and
  receipt.
