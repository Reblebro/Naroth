# Suite doctor gate

## Skip rules

- A skip count must equal the number of named skip lines.
- A named skip fails unless `allowed_skips` explicitly names that exact skip. `allowed_skips=None` allows nothing.
- A pass requires zero skips, or every skip named and allowed. Unnamed skips and count-only skips never pass.
- A skip failure names the suite, the skip name when one exists, and the stated count against the counted count.

## Run evidence rules

The suite report must prove that the whole test suite was discovered and run. `run_full_suite.py` writes `Run-Start: <epoch>`, `Run-Mode: full-discovery`, `Discovery-Root`, `Discovery-Pattern: test_*.py`, `Discovery-Modules: <count>`, one `Module-Tests: <module> <count>` line per discovered test file, and `Import-Failed: <module>` for an import failure.

### Filtered run check

- The suite is accepted only when `Run-Mode: full-discovery` is present. A missing mode fails with `whole-suite evidence missing: Run-Mode full-discovery marker not found`; a valid mode and timestamp are required as whole-suite evidence.
- A filter in a `Run-Mode`, `Discovery-Mode`, `Discovery-Pattern`, `Discovery-Scope`, `Discovery-Path`, `Run-Command`, `Command`, `Invocation`, `Run-Args`, `Filter`, `Filtered`, `Filter-Args`, or `python`/`pytest`/`unittest` header line fails with `filtered run rejected: <reason>`. The reason names what was filtered: `name filter -k <pattern>`, `module filter -m <module>`, `single file path <file>`, `discover limited to folder <folder>`, `discovery pattern <pattern> filters modules`, a non-`full-discovery` run mode, or the reported filter header.

### Empty or missing module check

- A discovered module with `Module-Tests: <module> 0` fails with `empty module: <module> ran 0 tests`.
- A module import failure fails with `module import failed: <module> failed to import`. The gate reads `Import-Failed: <module>`, `unittest.loader._FailedTest.<module>`, `ImportError while importing test module '<module>'`, and `Failed to import test module: <module>`, even when the runner's final status line says `OK`.
- A `Discovery-Modules` count that does not match the number of `Module-Tests` lines fails with `module evidence mismatch: Discovery-Modules says <declared> but Module-Tests lists <listed>`.

### Stitched evidence check

- The suite log must have `Run-Start: <epoch>`. A missing marker fails with `suite log has no start marker (Run-Start: <epoch>)`.
- The coverage report must have `Coverage-Start: <epoch>` and `Coverage-Tests: <suite test count>`. Missing markers fail with `stitched_evidence: coverage data is missing start time or test count markers (Coverage-Start:, Coverage-Tests:)`.
- A missing coverage report when the suite log is present fails with `stitched_evidence: coverage data is missing: <coverage path>; suite log present <suite path>`.
- A different start time fails with `stitched_evidence: start time differs: suite log Run-Start <suite start>, coverage data Coverage-Start <coverage start>; coverage data is stale` when coverage is older, or `...; suite log is stale` when the suite log is older.
- A different test count fails with `stitched_evidence: test count differs: suite log says <suite count>, coverage data says <coverage count>; coverage data is stale` when coverage has fewer tests, or `...; suite log is stale` when coverage has more tests.
- A coverage report or raw coverage log older than the suite log fails with `stitched_evidence: coverage file <coverage path> is older than suite log <suite path>; coverage data is stale`.
- Equal start times, equal test counts, and equal or newer coverage file times are accepted.

## Commit binding rules

Every evidence file carries the commit SHA it was produced from:

- The suite log `Run-Start:` line has `commit=<40-hex SHA> dirty=<yes|no>`; the suite `Commit:` line and `Summary:` line also carry `commit=<40-hex SHA>`, and `Dirty:` / `Summary:` carry the dirty state.
- The coverage report `Coverage-Start:` line has `commit=<40-hex SHA> dirty=<yes|no>`, with `Coverage-Commit:` and `Coverage-Dirty:` lines as summary evidence. The raw coverage log carries the same header.
- The gate reads these fields and its suite, coverage, and overall summaries name the accepted evidence commit.

The commit under test is the current `HEAD`. The gate refuses a run when the evidence commit does not match `HEAD`:

- Mismatched commit: `evidence commit mismatch: suite evidence commit <evidence SHA> does not match commit under test <HEAD SHA>; evidence is stale` (or `...; commit under test is stale` when `HEAD` is older than the evidence), and the same message for `coverage evidence`.
- Suite and coverage disagree: `evidence commit mismatch: suite log commit <suite SHA> does not match coverage data commit <coverage SHA> (commit under test <HEAD SHA>); <side> is stale`.
- Summary disagrees with its start line: `evidence commit mismatch: <primary> commit <primary SHA> does not match <side> summary commit <summary SHA> (commit under test <HEAD SHA>); <side or line> is stale`.
- Missing commit: `evidence is unbound: suite log Run-Start line has no commit SHA`, `evidence is unbound: suite summary has no commit SHA`, or `evidence is unbound: coverage data has no commit SHA`. An unbound log never passes as bound.

### Dirty tree rule for the release gate

`run_full_suite.py` records `dirty=yes` when `git status --porcelain` had uncommitted changes when the run started, and `dirty=no` for a clean tree. The gate accepts only clean evidence. Any suite or coverage evidence marked dirty is refused for the release gate with `dirty tree evidence refused: suite log Run-Start commit <SHA> reports dirty tree; release gate requires clean evidence` or `dirty tree evidence refused: coverage data commit <SHA> reports dirty tree; release gate requires clean evidence`.

A real-tree run that produces bound evidence at one commit is refused when re-gated at the next commit: the refusal names the evidence commit, the commit under test, and says `evidence is stale`.
