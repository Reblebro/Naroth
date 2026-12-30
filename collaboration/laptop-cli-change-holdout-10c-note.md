# Third change-task holdout: 10 rows from whole CPython 3.12.3 stdlib files (sealed, unseen)

- File: `collaboration/laptop-cli-change-holdout-10c.json`
- JSON sha256: `d3eb6a7e37923c5d19c07777add021680765d47ec4529d1fba5c42ba618d5a91`
- Rows: 10 (`RC1` to `RC10`), levels Simple and MAX, prompt: `One of the tests fails. Fix the code.`
- Source: CPython tag `v3.12.3`, tag commit `f6650f9ad73359051f3e558c2431a109bc016664`.
- Every row uses a whole `Lib/<module>.py` file from that tag. Each defect reverses one real upstream bug-fix hunk. The row file is renamed `cp_<module>.py` so it does not shadow the stdlib module during tests or CLI runs. File text is unchanged except for the reversed hunk.
- Status: sealed. No CLI run was done on these rows in this build job.

## Rows

| Row | Project | File | Version | Upstream fix commit | File lines | Defect origin | Changed lines | Shape |
|---|---|---|---|---|---:|---|---:|---|
| RC1 | CPython | `Lib/difflib.py` | Python 3.12.3 | `3209cbd99b6d65aa18b3beb124fac9c792b8993d` | 2056 | upstream_revert | 8 | missing default arguments |
| RC2 | CPython | `Lib/textwrap.py` | Python 3.12.3 | `b81c833ab51fb7d7f0f8eaace37f60ef7455aa85` | 491 | upstream_revert | 12 | wrong long-word hyphen break |
| RC3 | CPython | `Lib/calendar.py` | Python 3.12.3 | `0595ed21badc29b5c76602e32db9f5f1b8f0ba06` | 798 | upstream_revert | 4 | extra spacing/newline in printed calendar |
| RC4 | CPython | `Lib/glob.py` | Python 3.12.3 | `d65cd8bc4e3a4d070385e2236332c14b63daeada` | 252 | upstream_revert | 3 | wrong recursive glob non-directory check |
| RC5 | CPython | `Lib/csv.py` | Python 3.12.3 | `d0679c12398579fe9f10e78b6332dded119e4697` | 451 | upstream_revert | 3 | wrong extrasaction case handling |
| RC6 | CPython | `Lib/pathlib.py` | Python 3.12.3 | `9ffef4d797400de89fa9652fac99a4a171d05aed` | 1435 | upstream_revert | 3 | wrong path-name validation |
| RC7 | CPython | `Lib/ipaddress.py` | Python 3.12.3 | `9e73c71aa90d8785e2e107595b4f9927a9a06a13` | 2299 | upstream_revert | 3 | missing pickling reduce for scoped IPv6 address |
| RC8 | CPython | `Lib/uuid.py` | Python 3.12.3 | `d02eb8a713db8708a7981fe1ba801efaf606a359` | 793 | upstream_revert | 3 | wrong exception message |
| RC9 | CPython | `Lib/fractions.py` | Python 3.12.3 | `e08179216bb0481d7a58800bc8bac63cc97952a8` | 988 | upstream_revert | 20 | wrong rational parsing regex |
| RC10 | CPython | `Lib/shlex.py` | Python 3.12.3 | `56624a99a916fd27152d5b23364303acc0d707de` | 345 | upstream_revert | 3 | wrong punctuation splitting with whitespace_split |

## Shape counts

| Shape group | Count | Rows |
|---|---:|---|
| missing_or_wrong_default | 1 | RC1 |
| wrong_output_formatting | 2 | RC2, RC3 |
| wrong_boundary_or_validation | 4 | RC4, RC5, RC6, RC10 |
| missing_pickling_method | 1 | RC7 |
| wrong_exception_message | 2 | RC8, RC9 |

Two-line or wider fix rows: 10 of 10 (all 10 have at least 2 changed diff lines). Files longer than 150 lines: all 10.

## Upstream fix subjects

- RC1: `3209cbd99b6d65aa18b3beb124fac9c792b8993d` - [PATCH] bpo-40394 - difflib.SequenceMatched.find_longest_match default args (GH-19742)
- RC2: `b81c833ab51fb7d7f0f8eaace37f60ef7455aa85` - [PATCH] bpo-28660: Make TextWrapper break long words on hyphens (GH-22721)
- RC3: `0595ed21badc29b5c76602e32db9f5f1b8f0ba06` - [PATCH] Issue #28255: calendar.TextCalendar.prweek() no longer prints a space after a weeks's calendar.  calendar.TextCalendar.pryear() no longer prints redundant newline after a year's calendar.  Based on patch by Xiang Zhang.
- RC4: `d65cd8bc4e3a4d070385e2236332c14b63daeada` - [PATCH] [3.12] gh-79382: Fix recursive glob() with trailing "**" (GH-115134) (GH-115290)
- RC5: `d0679c12398579fe9f10e78b6332dded119e4697` - [PATCH] bpo-44512: Fix handling of extrasactions arg to csv.DictWriter with mixed or upper case (#26924)
- RC6: `9ffef4d797400de89fa9652fac99a4a171d05aed` - [PATCH] [3.12] GH-110488: Fix two small issues in `pathlib.PurePath.with_name()` (GH-110651) (#110678)
- RC7: `9e73c71aa90d8785e2e107595b4f9927a9a06a13` - [PATCH] [3.12] gh-110196: Fix ipaddress.IPv6Address.__reduce__ (GH-110198) (GH-111191)
- RC8: `d02eb8a713db8708a7981fe1ba801efaf606a359` - [PATCH] Issue #19164: Improve exception message of uuid.UUID()
- RC9: `e08179216bb0481d7a58800bc8bac63cc97952a8` - [PATCH] [3.12] gh-114014: Update `fractions.Fraction()`'s rational parsing regex (GH-114015) (#114023)
- RC10: `56624a99a916fd27152d5b23364303acc0d707de` - [PATCH] bpo-28595: Allow shlex whitespace_split with punctuation_chars (GH-2071)

## Validation and newness

- Each row baseline test fails with exactly one test failure (`FAILED (failures=1)`, `Ran 1 test`). Each recorded `fixed_files` passes the same test.
- No row name, module, test file, or non-config file hash matches the first two sets (`10` and `10b`).
- All row modules are copies of CPython v3.12.3 stdlib files, checked against the tag raw files by SHA-256 before defect reversal.
- No CLI run was executed on these rows.

## Weak points and differences from the real thing

- Tests are small targeted tests written here, not the upstream full test suite. They pin the one defect and pass on the upstream fix, but they do not cover the full module.
- Row files are renamed `cp_<module>.py`; they do not use the original `Lib/<module>.py` path or package layout.
- RC1 (difflib): the upstream commit also changed the class docstring, but a later CPython refactor removed that line from v3.12.3. The row reverses the remaining code hunks (`find_longest_match` defaults and bounds handling).
- RC9 (fractions): the upstream commit re-aligned the whole regex block. The row reverses the whole block, so the diff has 20 changed lines while the semantic fix is the `d*` to `\d*` change. Its test checks the ValueError message for `Fraction("123.dd")`, not a normal value.
- RC8 (uuid) checks exact TypeError message text. RC9 checks exact ValueError message text. Those are real behavior contracts but message wording is brittle.
- RC1 and RC7 wrap an exception in `self.fail(...)` so the baseline failure is an assertion failure instead of an unhandled error.
- Some rows depend on temp files or stdout capture (RC3, RC4); they are deterministic here but less pure than value-return tests.
