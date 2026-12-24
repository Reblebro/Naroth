# Acorn 006 closeout confirmation: docs alignment at 66349c2 (2026-12-22)

Target: `fleet/acorn-literal-unpacking` at
`66349c2feebe25eb98d2c3fc8f0c5f864f7d8f2f` (`66349c2`).
`git rev-parse FETCH_HEAD` and `git -C /tmp/a74/target rev-parse HEAD` both
returned this hash. The detached target worktree was clean and was never
edited. All work stayed on `work/accuracy-auditor`.

Parent: `c5aeb48026b473c900e641b316aa266549d90dda` (`c5aeb48`).
Commit title: `Acorn 006: align deferred-body docs`.
Diff `c5aeb48..66349c2`: **only `README.md`** (`git diff HEAD^ HEAD
--name-only` gives `README.md`; no code or test file changed). The diff has
two text edits:
- `README.md:63`: the restored-import rule now names calls **outside** a
  lambda, generator or comprehension body; function-local imports bind
  **direct** calls; decorators, defaults and annotations follow their
  evaluation time; and a matched call inside a lambda, generator or
  comprehension body is refused when a wildcard exists anywhere in the
  module, even when source order would be safe, with a refusal chosen over a
  wrong `checked`.
- `README.md:67`: adds the same words, **even if source order would be
  safe**, to the precision-limit explanation.

Behavior-relevant change: **none**. The code path at `c5aeb48` already
refused matched calls inside lambda, generator and comprehension bodies when
a wildcard exists anywhere; this commit only aligns the `README.md:63`
wording with `README.md:67` and the tested behavior.

## Tests at 66349c2

`cd /tmp/a74/target/naroth && env PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -q test_acorn`

Summary lines:

```
Ran 39 tests in 2.611s

OK
```

`ACORN_RC=0` (`/tmp/a74/test_acorn.log`), plus the normal transfer and
binding summary lines. Worker reported 39 tests OK in 21.086s; count and
result match, timing differs by environment.

## Holdouts at 66349c2

- 40-row closeout holdout, unchanged
  (`audit_holdouts/acorn006_closeout_holdout.py`): **SUMMARY 39/40 PASS**,
  `RC=1` (`/tmp/a74/closeout.log`). Same single row as at `c5aeb48`:
  `AC06_eager_comprehension_before_wildcard` returns `unsupported_source`,
  reason `module name shadowed` (conservative refusal documented in
  `README.md:63` and `:67`). No change from `c5aeb48`.
- 15-row class-body scope holdout, unchanged
  (`audit_holdouts/acorn006_classbody_scope_holdout.py`): **SUMMARY 15/15
  PASS**, `RC=0` (`/tmp/a74/scope.log`). No change from `c5aeb48`.

## Verdict

**`66349c2f` is the Acorn 006 closeout tip.** It is a README-only alignment
after `c5aeb48`, with no behavior change and the same test and holdout
results.

Before merge to main: only the owner's merge decision remains. No audit
blocker is open; this audit did not merge, deploy, or push to main, and did
not edit any Acorn branch.

## What could not be verified

- Worker timing (`21.086s`): our run was 39 tests OK in `2.611s`; count and
  result match.
- Full Naroth repository suite: not run in this small confirmation; the
  Acorn test file and both requested holdouts were run from the clean
  detached target worktree.

## Commands

```
cd /workspace/chats/eb582d49656218e72cab2998
git rev-parse FETCH_HEAD
git worktree add --detach /tmp/a74/target 66349c2feebe25eb98d2c3fc8f0c5f864f7d8f2f
git -C /tmp/a74/target rev-parse HEAD
git -C /tmp/a74/target rev-parse HEAD^
git -C /tmp/a74/target diff c5aeb48026b473c900e641b316aa266549d90dda HEAD --name-only
git -C /tmp/a74/target diff c5aeb48026b473c900e641b316aa266549d90dda HEAD
python3 -B audit_holdouts/acorn006_closeout_holdout.py --checkout /tmp/a74/target
python3 -B audit_holdouts/acorn006_classbody_scope_holdout.py --checkout /tmp/a74/target
cd /tmp/a74/target/naroth
env PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -q test_acorn
```
