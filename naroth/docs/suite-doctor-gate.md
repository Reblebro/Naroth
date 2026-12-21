# Suite doctor gate

## Skip rules

- A skip count must equal the number of named skip lines.
- A named skip fails unless `allowed_skips` explicitly names that exact skip. `allowed_skips=None` allows nothing.
- A pass requires zero skips, or every skip named and allowed. Unnamed skips and count-only skips never pass.
- A skip failure names the suite, the skip name when one exists, and the stated count against the counted count.

## Run evidence rules

The suite report must prove that the whole test suite was discovered and run. `run_full_suite.py` writes `Run-Start: <epoch>`, `Gate-Version: <gate version>`, `Producer-Version: <producer version>`, `Run-Command: <exact command line>`, `Run-Environment: <JSON environment snapshot>`, `Run-Mode: full-discovery`, `Discovery-Root`, `Discovery-Pattern: test_*.py`, `Discovery-Modules: <count>`, one `Discovery-Module: <module>` line and one `Module-Tests: <module> <count> passed=<p> failed=<f> errors=<e> skipped=<s> result=<pass|fail|skipped|import-error|empty> time=<seconds>s` line per discovered test file, and `Import-Failed: <module>` for an import failure. The producer also accepts `NAROTH_SUITE_ROOT` to point full discovery at a small module set without changing the default Naroth root.

### Filtered run check

- The suite is accepted only when `Run-Mode: full-discovery` is present. A missing mode fails with `whole-suite evidence missing: Run-Mode full-discovery marker not found`; a valid mode and timestamp are required as whole-suite evidence.
- A filter in a `Run-Mode`, `Discovery-Mode`, `Discovery-Pattern`, `Discovery-Scope`, `Discovery-Path`, `Run-Command`, `Command`, `Invocation`, `Run-Args`, `Filter`, `Filtered`, `Filter-Args`, or `python`/`pytest`/`unittest` header line fails with `filtered run rejected: <reason>`. The reason names what was filtered: `name filter -k <pattern>`, `module filter -m <module>`, `single file path <file>`, `discover limited to folder <folder>`, `discovery pattern <pattern> filters modules`, a non-`full-discovery` run mode, or the reported filter header.

### Module coverage and empty or missing module check

Module coverage of the evidence. The loader discovers N test modules. The suite log must carry a per-module line for every one, with its own test count and result. The gate refuses when a discovered module has no line, when a module line has zero tests, or when a module's tests are all skipped. Name the module in the message.

- Missing module line: a `Discovery-Module: <module>` entry with no matching `Module-Tests: <module> ...` line fails with `missing module evidence: <module> has no Module-Tests line`.
- Zero tests: a module with `Module-Tests: <module> 0 ...` fails with `empty module: <module> ran 0 tests`.
- All skipped: a module whose skipped count equals its test count, or whose `result` is `skipped`, fails with `all tests skipped in module: <module> (skipped=<s>, tests=<count>)`.
- Module import error: a module whose `result` is `import-error` fails with `module import failed: <module> failed to import`. A module import failure fails with that message from `Import-Failed: <module>`, `unittest.loader._FailedTest.<module>`, `ImportError while importing test module '<module>'`, and `Failed to import test module: <module>`, even when the runner's final status line says `OK`.
- An import error in any discovered module fails the gate even when the other modules pass. The suite run cannot pass on the rest; every discovered module must import and run.
- A `Discovery-Modules` count that does not match the number of `Module-Tests` lines fails with `module evidence mismatch: Discovery-Modules says <declared> but Module-Tests lists <listed>`.

### Module count, arithmetic, time, command and environment checks

The gate checks that the module evidence is true, not just present.

- Count agreement: every `Module-Tests: <module> <count>` line is compared with the number of tests that `unittest` discovery collects for that module now, without running tests. A mismatch fails with `module count mismatch: <module> log says <log count> tests but unittest loader collects <loader count>`. A loader collection failure fails with `module count check failed: cannot collect unittest loader counts: <detail>`.
- Independent module set: the gate re-runs `unittest.defaultTestLoader.discover` against the real tree and compares its module names with both `Discovery-Module` and `Module-Tests` names. It refuses a known module omitted from the log with `loader module missing: <module> has no Module-Tests line` or `loader discovery missing: <module> has no Discovery-Module line`. It refuses an invented name with `unknown module evidence: <module> is not collected by unittest loader` or `unknown discovered module: <module> is not collected by unittest loader`.
- Independent result sample: when the other suite checks pass, the gate copies the Naroth tree to a temporary scratch directory and runs `test_bridge48.py` there (or the first logged module if it is absent). It compares `count`, `passed`, `failed`, `errors`, `skipped`, and `result` with the producer line. A difference fails with `sample module mismatch: <module> <field> log says <value> but scratch run says <value>`. A scratch run error fails with `sample module check failed: <module>: <detail>`.
- Arithmetic agreement: inside each module line, `tests` must equal `passed + failed + errors + skipped`. A mismatch fails with `module arithmetic mismatch: <module> says tests=<count> but passed=<p> + failed=<f> + errors=<e> + skipped=<s> = <sum>`. A missing field fails with `module arithmetic mismatch: <module> line is missing <field>`.
- Time agreement: every module line must carry `time=<seconds>s`. The suite total time from `Summary:` (or the `Ran ... in ...s` line) must be within 5 percent of the sum of the per-module times. A wider difference fails with `suite time mismatch: suite total time <total>s is not within 5% of module time sum <sum>s`. A module line without a time fails with `module time missing: <module> has no time on Module-Tests line`.
- Command and environment: the suite log and the coverage report must each carry a non-empty `Run-Command:` line and a non-empty `Run-Environment:` line. A missing command line fails with `missing run command: <suite log|coverage report> has no Run-Command line`; a missing environment line fails with `missing run environment: <suite log|coverage report> has no Run-Environment line`. The producer records the actual process command line and a sorted JSON snapshot of its environment; secret-like values are replaced by `<redacted>`.

## Gate version binding

Gate version binding. The evidence must record the gate version that judged it, and the version of the tool that produced it. A mismatch with the running gate refuses, with both versions named, so evidence from an older gate cannot be replayed as current.

Both the suite log and the coverage report must carry `Gate-Version:`, `Producer-Version:`, `Run-Command:` and `Run-Environment:` lines. The running gate records its `GATE_VERSION` and the producer records `PRODUCER_VERSION` in `run_full_suite.py` and in the coverage driver evidence.

- Gate version mismatch: `gate version mismatch: <suite|coverage> gate version <evidence version> does not match running gate version <running gate version>; evidence gate is stale`.
- Producer version mismatch: `producer version mismatch: <suite|coverage> producer version <evidence version> does not match running producer version <running producer version>; evidence producer is stale`.
- Missing version: `gate version unbound: <side> has no Gate-Version (running gate <version>)` or `producer version unbound: <side> has no Producer-Version (running producer <version>)`. Unbound version evidence never passes.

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
