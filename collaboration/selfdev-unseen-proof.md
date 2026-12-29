# Naroth unseen-defect proof (Worker 9, second run)

Base commit: `9d592208d0c10bb77392c9db2f2d25fa70c768da` (green CLI head, `work/laptop-coding-cli`).

Naroth command run for every defect (Smart, fresh copy per defect):

```bash
naroth run --repo <copy> --task "One of the tests fails. Fix the code." --level Smart --allow-tests --plain --json
```

Naroth was not shown the diff, the fix, or the test name. Naroth was not tuned to these defects.

## Per-defect results

| Defect | Source (pinned commit) | Verdict | Strategy | Changed file | Commit | Receipt |
| --- | --- | --- | --- | --- | --- | --- |
| unseen_replace (`replace()` leaking a padding value for an empty iterable) | more-itertools `af341af7fd98bd77246930eed7260ee64f83201e` (Fix replace() leaking a padding value for an empty iterable) | refused | none (planner refused: no direct literal expected value) | none | none | `collaboration/selfdev-unseen-receipts/unseen_replace.json` |
| unseen_one_only (`one()`/`only()` dropping a falsy user-supplied exception) | more-itertools `def2dabea858b6ecb84ee0c52e6e07929f2c409c` (Fix one()/only() dropping a falsy user-supplied exception) | refused | none (planner refused: no direct literal expected value) | none | none | `collaboration/selfdev-unseen-receipts/unseen_one_only.json` |
| unseen_seekable (relative seek after seeking past end) | more-itertools `9cb9bf106364ece6ec66890398dc82a723c850de` (Fix relative seek after seeking past end) | refused | none (planner refused: no direct literal expected value) | none | none | `collaboration/selfdev-unseen-receipts/unseen_seekable.json` |
| unseen_interpose (`interpose([])` raising StopIteration) | toolz `d2eba0374a452c2b18fe188b04527e22bda3548c` (Fix interpose([]) raising StopIteration) | refused | none (planner refused: no direct literal expected value; failing test is an error, not an assertion) | none | none | `collaboration/selfdev-unseen-receipts/unseen_interpose.json` |
| unseen_numeric_range (numeric_range equality and hashing above sys.maxsize) | more-itertools `c629214760c78c0a2235e896d335cccfb3a64466` (Fix numeric_range equality and hashing above sys.maxsize) | refused | none (planner refused: test output could not be parsed) | none | none | `collaboration/selfdev-unseen-receipts/unseen_numeric_range.json` |

Counts: fixed 0, refused 5, wrong edit 0. No per-defect commits were made because no defect was fixed.

## Full module test

Command:

```bash
cd naroth && PYTHONPATH=. python3 -B -m unittest tests.test_naroth_cli
```

Result: `Ran 733 tests in 1263.465s`, `OK`.

## Still unproven

- Whether Naroth can fix any of these five defect classes (it refused all five).
- Whether a wrong edit would occur on a defect Naroth does plan (none occurred here).
- Chat-path behavior in this linked-worktree environment (the module passed on the untouched base).
```