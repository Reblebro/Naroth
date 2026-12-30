# Second change-task holdout: 10 rows (sealed, unseen)

- File: `collaboration/laptop-cli-change-holdout-10b.json`
- JSON sha256: `17650ba3d4eea04d4ec2469aeda91ba16461743368c612bdb9ecfda6f7f88dac`
- Archive: `collaboration/laptop-cli-change-holdout-10b.tar.gz` (contains only the sealed JSON file)
- Archive sha256: `b16b48dcfd46f7f9efce00de09665fcc217622b6c42d2436ec1f7a225c8b2d42`
- Rows: 10 (`NH1` to `NH10`), levels Simple and MAX, same prompt as the first set: `One of the tests fails. Fix the code.`
- Status: sealed. No CLI run was done on these rows in this build job.

## Row shapes

| Shape | Count | Rows |
|---|---|---|
| Multi-statement function | 3 | NH1, NH2, NH3 |
| Function with default arguments | 2 | NH4, NH5 |
| Small class with methods | 2 | NH6, NH7 |
| Code that raises | 3 | NH8, NH9, NH10 |
| Two-line fix (subset) | 4 | NH2, NH5, NH7, NH9 |

Each row has one source file, one failing test file, `.naroth.json`, recorded `fixed_files`, expected diff text, and a `needs_multiple_line_change` flag. Each source fails exactly one test (`FAILED (failures=1)`, `Ran 1 test`). Each recorded fixed file passes the same test. Tests and config stay unchanged.

## Newness checks

- All row IDs, repo names, module names, class names, function names, and test names are new. No name collision with CT1 to CT10 or with probe target names.
- No source or test file matches a first-set file. `.naroth.json` is the same shared runner config by design.
- No 4-line normalized code block is shared with any first-set source or test file. Maximum whole-text similarity to a first-set file is 0.70 (test boilerplate only).
- No distinctive long source or test line appears in Naroth `dce4792` source or in earlier own-branch holdout files. Only common words (`__init__`, `cost`, `fits`) appear elsewhere.
- Probe rows G01 to G30 target Naroth source code. These rows use new modules and code that is absent from Naroth `dce4792`.

## Weak points

- These are fresh tiny runnable modules, not code lifted from an existing project or the standard library. If "real Python code" means code from a real external codebase, all 10 rows are weaker on source realism than a set taken from such a codebase.
- The raise rows NH8, NH9, and NH10 pin exact exception type or message text. The tests state that contract, but message wording is less natural than a value check.
- The tests have few cases per row (3 to 5 assertions), like the first set. They pin the intended behavior, not every possible edge case.
