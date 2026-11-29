# Seth development history

## v0.51 — Persistent correspondence

Adds bounded diagnostic summary requests and informational notes to the v0.50 mailbox. The local worker polls GitHub when configured; scheduled ChatGPT reviews are separate. No new neural training.

## v0.50 — Communication mailbox

Adds structured ping and report status requests, with Dropbox receipts and duplicate suppression.

---

# Seth Native v0.49: Build diagnostics collaboration

New `build_report.py` (`seth-native49 build-report` after full installation) accepts an existing, explicitly selected C/C++ compiler log plus local Git checkout. It classifies GCC/Clang-style and MSVC-style diagnostic lines and common linker failures, attaches the current local HEAD and caller-reported exit code, and exports an atomic deduplicated JSON summary to the existing Dropbox sync folder. No build execution, Git mutation, remote commands, or source modification by the reader. By default no raw messages, source filenames, or absolute paths are exported. `--source-locations` opts into existing selected-repository-relative C/C++ file paths and line/column numbers. Cross-platform paths that cannot be resolved in the selected checkout are omitted. Heuristics do not establish root cause or build success; current HEAD is not proof of the revision actually compiled. The report is bounded to 16 MiB input and 128 event records; counts and omissions are reported.

From the extracted directory on Pop!_OS, run an explicitly chosen local build and publish its summary:

```bash
repo="$HOME"/'.steam/debian-installation/steamapps/common/!Scale'
log="$HOME/Downloads/scale-build-v49.log"
(cd "$repo" && bash ./build.sh) > "$log" 2>&1
result=$?
python3 build_report.py --project scale-build --repo "$repo" --log "$log" --exit-code "$result" --source-locations --destination "$HOME/Dropbox/Seth-Bridge"
```

The separate user-invoked build script may replace the local executable; the report reader does not run it. Preview by omitting `--destination`. The v0.48 report bridge remains available, with v0.49 release metadata. No tester compute enrollment, background remote execution, automatic startup, or automatic code deployment is implemented. All checkpoints unchanged. Targeted test fixture: 8 recognized compiler/linker lines of 9 total; actual disposable C++ compile: one undeclared-name error at source line 1, column 21, exit 1. 669/669 engineering tests passed (10 new). No actual !Scale build or remote Git mutation performed. Infrastructure and independent self-development rough estimates remain 78/100 and 20/100; overall intelligence unmeasured. The GitHub connector separately returned 404 for the reported local commit while retrieving main's build.sh successfully; remote equality remains unverified. Evidence: `self-development-v49.json`, `build-example-v49.json`, `tests-v49.log`.

---

# Seth Native v0.48: Selected Report Synchronization

New `report_bridge.py` (also `seth-native48 report-bridge` after full installation) exports opt-in selected diagnostic summaries and/or a local Git HEAD to an existing local sync directory. Dropbox desktop synchronization is separate and not implemented by this program. No source files are edited or executed, no remote Git operations or credential reads are required, and no command receiver, remote execution, code deployment or automatic upgrade mechanism is added. Git HEAD is not proof that a build used that commit, that uncommitted files match it, or that it exists remotely. The project label determines the output filename (`anubis.json` or `scale.json`); use a dedicated sync folder and a single writer per filename.

From the extracted directory, preview with `python3 report_bridge.py --project anubis --log "$HOME/Downloads/Anubis-V28-Retest.log"`. Publish the summary by adding `--destination "$HOME/Dropbox/Seth-Bridge"`; that directory must already exist. Add `--watch 30` to repeat while the foreground process runs, Ctrl+C to stop. The watcher writes only when the report changes; input failures retain the last published report, which can therefore be stale. Check the synchronized file modification time. Summary mode contains the selected log fingerprint, counts and line positions, not raw log text or local paths. One-shot `--include-evidence` includes raw excerpts and potentially sensitive data; preview before adding the destination, and use a separate project label for evidence if desired. Watch mode disallows raw excerpts. No automatic startup or persistent system service is added. The dashboard remains separately launchable with `python3 collaboration_dashboard.py --log "$HOME/Downloads/Anubis-V28-Retest.log"`.

For Git identity: `python3 report_bridge.py --project scale --repo "$HOME/.steam/debian-installation/steamapps/common/!Scale" --destination "$HOME/Dropbox/Seth-Bridge"` if that directory is the local Git checkout; otherwise select the actual checkout. No remote operations. These standalone commands require only Python 3, and Git for the optional repo argument; full neural installation is not necessary.

Anubis parser now recognizes the explicit `[pengu-jni] uncaught Dalvik exception in ...` form. On the archived actual 1,767-line log, matched lines increased from 16 to 17; the newly classified exception is at line 1648. The compact default report is 2,920 bytes. This is targeted recognition, not a general accuracy or intelligence score. Disposable Git repository tests verified two distinct committed HEADs, unchanged report suppression, atomic file replacement, summary privacy, watch refresh and failure handling. No actual GitHub push or Dropbox upload was performed in development. 659/659 automated tests passed (14 new). Isolated system-Python installation reproduced the report byte for byte. All checkpoint bytes unchanged. Self-upgrade readiness estimates remain 78/100 infrastructure and 20/100 independent development. Overall intelligence improvement unmeasured. Evidence: `bridge-example-v48.json`, `self-development-v48.json`, `tests-v48.log`.

---

# Seth Native v0.47: Anubis Log Recognition

Real user feedback: the v0.46 dashboard parsed 1,767 lines (167,520 bytes) of Anubis-V28-Retest.log but recognized zero events. The original archived log matches the user report SHA-256 exactly; rerunning v0.46 reproduces the report. v0.47 recognizes PenguDroid log severity wrappers, VM log messages, explicit unimplemented methods, missing classes/libraries, the unavailable Media NDK notice, and Berberis low-address fault fields. On the same actual log: 0 to 16 matched diagnostic lines (8 unimplemented methods, 3 missing dependencies, 1 availability notice, 1 low-address fault headline, 3 accompanying register-dump error lines). 580 explicit severity lines recognized; no native tombstone frames. Fault at line 1740 reports signal 11 and address 0xe8; no causal attribution or unique crash count is implied. Zero events now explicitly means no recognized events, not successful execution. This is a targeted test using the actual log to develop the patterns, not held-out generalization or intelligence measurement. Raw user logs are not bundled.

Dashboard now ignores URL query strings for its two exact read-only routes; the localhost-only binding, Host checks, no upload or execution endpoints remain. No additional dependencies for dashboard mode. Stop the existing dashboard using Ctrl+C, extract the v0.47 ZIP, then from the extracted directory run `python3 collaboration_dashboard.py --log "$HOME/Downloads/Anubis-V28-Retest.log"`. Open `http://127.0.0.1:8765/`. Review the report before sharing. Full installation remains optional for dashboard use; isolated system-Python installation reproduced the new report exactly. 645/645 tests passed (10 new). Checkpoint files unchanged. No new neural training, complex-code generation, independent runtime repair or automatic integration. Automatic PC startup and continuous availability remain future requirements, not implemented in this release. Infrastructure 78/100 and independent development 20/100 remain rough estimates. Overall intelligence improvement unmeasured.

Evidence: `self-development-v47.json`, `tests-v47.log`.

---

# Seth Native v0.46: Local Collaboration Dashboard and Project Inventory

Cumulative release from v0.45, including all v0.44 and v0.45 diagnostics. New `project_structure.py` inventories explicitly selected Python source files (functions, classes, import spellings and call sites with owner and line). Matching absolute import names to selected file stems produces possible links only; dynamic dispatch and actual import resolution are not established. No arbitrary source execution, automatic project scan, repair or modification. `crash_frames.py` now tracks contiguous runs of sequential native frame indices as well as individual frame counts. Four order-only synthetic changes and two unchanged controls were evaluated: v0.45 individual-frame comparison 2/6 correct, v0.46 run comparison 6/6. Runs are not necessarily complete stacks or unique crashes; interleaved logs may split or mix runs. Actual Anubis logs not tested.

Local dashboard: from the extracted directory, `python3 collaboration_dashboard.py --log "$HOME/Downloads/Anubis-V28-Retest.log"` (substitute actual file name if different). Optional `--previous` selects a second completed log; `--source file1.py file2.py` selects Python sources. Open `http://127.0.0.1:8765/` in a browser. Ctrl+C stops the server. The dashboard is a fixed snapshot; restart to refresh. Read-only, loopback-only, no upload, no shell or execution endpoint, no external assets, no direct ChatGPT connection. Do not expose it publicly. Copy or save one reviewed consolidated JSON report; `--json` prints that report without serving a website. Reports may contain sensitive log excerpts; inspect before sharing. No external Python dependencies are needed for these commands. The full installer also provides `~/.local/bin/seth-native46 dashboard` and `project-structure`. Previous native repair capabilities are retained. No new complex-code generation or neural training in this release; three native models and five packaged checkpoint files are unchanged.

635/635 automated tests pass (15 new). In a clean system-Python install, the dashboard JSON command succeeded with 2/2 selected Python modules, 21 definitions, 15 import entries and 199 syntactic call sites; first-session passed 3/3 model checks, 4/4 repair exercises and comprehension. The local HTTP test checks loopback binding, report download, invalid Host rejection, path traversal rejection and no POST endpoint. Real laptop installation, actual logs, fresh dependency downloads and direct external connectivity were not tested. Independent self-upgrading remains unproven (20/100 rough estimate, infrastructure 78/100). Overall intelligence improvement unmeasured.

Evidence: `self-development-v46.json`, `dashboard-example-v46.json`, `installed-dashboard-v46.json`, `installed-first-session-v46.json`, `tests-v46.log`.

---

# Seth Native v0.45: Native Crash Frame Comparison

Adds `crash_frames.py` and the installed `crash-frames` command. The new reader preserves v0.44's event summaries and inventories all recognized Android tombstone relative-PC frame lines, grouping exact module paths, offsets and optional Build IDs. It reports counts, top-frame counts, first and last line numbers and excerpts, plus unmatched frame lines. It compares the inventories of two completed logs, independently of headline counts. No crash-to-frame attribution, symbol resolution, root cause inference, code execution, editing or automatic transmission. An observed difference can reflect a different build, path, logging configuration or duration, rather than a software regression. Missing Build IDs do not establish identical binaries. Unsupported stack formats can be missed. All v0.44 input limits remain; the new limit is 1,024 distinct frame signatures. Over-limit inputs return errors. The reader now expands a leading `~` in the selected path. Review excerpts for private data before sharing.

Standalone, no dependency reinstall: `python3 crash_frames.py ~/Downloads/your-log.log > ~/Downloads/Seth-Anubis-report.json` from the extracted folder. Add `--previous /path/to/older.log` to compare versions. The installed command is `seth-native45 crash-frames` with the same arguments. No Codex required.

Paired synthetic feature benchmark: v0.44's structured headline comparator flagged 0/5 deliberate frame-only changes; v0.45's frame comparator flagged 5/5. Both left the unchanged control alone (1/6 versus 6/6 correct comparisons). Cases include a different library, offset, Build ID, a changed frame beyond the old 32-sample cap, and changed recurrence counts. The old reader could show some of these differences in raw excerpts, but did not provide structured frame comparisons. No real Anubis logs were tested. All 620 engineering tests passed (13 new); inherited SQLite ResourceWarnings were observed. The isolated system-Python installation reproduced the standalone report exactly. Packaged neural checkpoints unchanged; no training, independent runtime upgrades or broad intelligence assessment. Readiness estimates remain 78/100 infrastructure and 20/100 independent development. Evidence: `self-development-v45.json`, `frame-report-v45.json`, `tests-v45.log`.

---

# Seth Native v0.44: Project Log Assistance

Adds the standalone standard-library `project_logs.py` and the installed `project-logs` command. It reads only explicitly selected completed text files, recognizes common Android logcat threadtime/brief, Unity exception, Rust panic, fatal signal, error and warning patterns, groups repeated matching messages, retains first/last line numbers and counts, includes bounded context excerpts and up to 32 stack-frame samples, and compares two logs with stable signature IDs. Only labelled volatile PID/TID/address fields and whitespace are normalized; source locations and error codes are retained. Counts represent matching log lines, not unique crashes. An absent group does not prove a fix, and different logging duration, formatting or configuration may change counts. No root-cause diagnosis, automatic patching, source scanning or network access. Samples can contain private information: inspect before sharing. 32 MiB, 500,000 lines, 16 KiB per line and 256 unique groups per log; over-limit files produce an explicit input error, not a silently truncated count. Only regular files accepted. Files changing during read are rejected. Text excerpts are explicitly marked when clipped. Unsupported log patterns may be missed.

Run without reinstalling PyTorch: extract the ZIP, then `python3 seth-native-v44/project_logs.py /path/to/current.log > Seth-Anubis-report.json`. To compare with a previous log add `--previous /path/to/previous.log`. Or install normally with `bash install.sh` inside the extracted folder and invoke `~/.local/bin/seth-native44 project-logs` with the same arguments. No new dependencies for the standalone reader. Existing releases and checkpoints remain intact; the complete installer retains the v0.43 NumPy dependency and was tested only with system Python.

Validation: synthetic representative log pair (not actual Anubis output), 24,279 lines / 1,631,150 bytes, 268 matched event lines, four distinct signatures across both files, 16,621-byte comparison report, approximately 0.137 seconds in the development environment. All 14 new tests pass; total 607/607. Isolated installed command produced the exact same report as standalone. Packaged checkpoints unchanged. No new neural training, independent software upgrades, direct ChatGPT communication, or real Anubis logs tested. Readiness estimates unchanged (78/100 infrastructure, 20/100 independent development). Overall intelligence improvement unmeasured. Evidence: `self-development-v44.json`, `project-log-example-v44.json`, `project-log-example/`, `tests-v44.log`.

---

# Seth Native v0.43: Second Collaboration Session

The first user-run v0.42 report passed all three model checks, four fixed repairs (105 final checks), and the fixed comprehension example with two CPU threads. This release retains those diagnostics and adds `seth-native43 second-session`, six new detached calculation exercises and two code-flow examples, all fixed and inspectable. The command reports both successes and failures with candidate source, diffs, final oracle checks, and the baseline diagnostics. No personal files, network requests, source execution, or modifications. The scope is educational and not independent runtime repair. The report exits 1 when an exercise needs review; the JSON remains available. Two of six follow-up repairs were not solved in the disposable installation; both comprehension examples and 80/112 fresh final calculation checks passed. No repair-engine changes, no neural training, and no change in overall intelligence measured. All 593 engineering tests pass (7 new). The default fresh virtual-environment installer now installs NumPy from PyPI to address the missing NumPy warning observed in the user's first report; the actual package download path was not tested. System-Python installation succeeded. Existing v0.42 remains intact; v0.43 starts from packaged checkpoints, not locally modified weights. All five packaged checkpoint files unchanged. No direct ChatGPT connection or automatic integration. Readiness estimates remain 78/100 infrastructure and 20/100 independent development.

Install: extract ZIP, `cd seth-native-v43`, `bash install.sh`. Then `~/.local/bin/seth-native43 second-session > ~/Downloads/Seth-second-session.json`. Inspect before manually sharing. Evidence: `second-session-example-v43.json`, `self-development-v43.json`, `tests-v43.log`.

---

# Seth Native v0.42: First Collaboration Session

First-install diagnostics: `~/.local/bin/seth-native42 first-session > ~/Downloads/Seth-first-session.json`. The report checks the three packaged native model checkpoints using a fixed forward pass, runs four known detached calculation repairs against independent oracle outputs, and includes a fixed static flow-comprehension brief. It reports model fingerprints, selected training steps, Python/PyTorch versions, CPU thread setting, timings, generated arithmetic diffs, and test outcomes. Missing or invalid checkpoints or failed exercises are reported rather than treated as successes. A nonzero exit status means a report needs review. No personal files or other projects are scanned, no networking or automatic transmission, no arbitrary generated code execution, no live changes or independent upgrades. Inspect the report before sharing it manually. This is not a broad intelligence benchmark or proof of self-development.

First installation on Pop!_OS: extract the ZIP, enter `seth-native-v42`, and run `bash install.sh`. The installer requires Python 3 with venv support and downloads the CPU PyTorch dependency if absent from its environment; no Codex or Ollama account, API key or pretrained model is required. For an existing compatible system PyTorch installation, `SETH_USE_SYSTEM_PYTHON=1 bash install.sh` is available. Do not run the installer with sudo. Previous versions are not prerequisites. Then run the first-session command above and share the JSON manually with a reviewer. The current launcher is command-line, not a general chat interface.

Fresh disposable installation using system Python succeeded: 3/3 model forward checks, 4/4 known repairs, 105/105 independent final input checks and one correct fixed flow brief. All 586 engineering tests pass (7 new). All five packaged checkpoint files unchanged. Neither fresh dependency download nor actual laptop performance was tested. No direct ChatGPT connection or independent runtime modification. Readiness estimates unchanged (78/100 infrastructure, 20/100 genuine independence); overall intelligence change unmeasured. Evidence: `first-session-example-v42.json`, `self-development-v42.json`, `tests-v42.log`.

---

# Seth Native v0.41: Shareable Code Comprehension

Adds `flow-brief SOURCE ENTRY`, a read-only JSON export for manually sharing a short standalone teaching example and its static provenance with a reviewer. The report retains the complete user-selected source, SHA-256, entry, value and control input lists, original return-graph nodes and call summaries. Nonreturn computation nodes are omitted; call argument/result IDs outside the retained graph may therefore have no corresponding node. Call result membership is not proof that the call contributed to the return value. No source execution, network connection, automatic transmission, code editing, or deployment. Inspect source before sharing; this is not a redaction tool. All previous source grammar and limits still apply.

On 240 previously generated targeted examples, the compact report preserved all source bytes, input roles and retained non-input graph nodes. Compared with minified full JSON plus source, aggregate size was 241,641 to 216,148 bytes (10.55% less); every example was smaller. This measures packaging, not new reasoning accuracy. 579/579 tests passed (10 new). Disposable system-Python installation reproduced the example byte-for-byte. Five packaged checkpoints are unchanged. No live connection, independent runtime repairs, or integration was demonstrated. Actual laptop performance and real user-state migration were not tested. Existing infrastructure and independent readiness estimates remain 78/100 and 20/100. Overall intelligence improvement unmeasured.

Example from the extracted directory: `seth-native41 flow-brief flow-example-v40.py.txt invoice > review.json`. Review the JSON before manually sharing it. Evidence: `flow-brief-example-v41.json`, `self-development-v41.json`, `tests-v41.log`, `installed-brief-v41.json`.

---

# Seth Native v0.40: Conditional Value Flow

Extends `function-flow SOURCE ENTRY` for small detached educational examples with conditional assignments, nested branches, conditional expressions and single comparisons. The returned graph distinguishes possible returned-value inputs from predicates controlling a returned choice; an input can occur in both roles. Both branches are statically examined, and branch-local names must be assigned on both paths before later use. The reader preserves the old straight-line graph representation. It never executes supplied code, changes projects or evaluates whether a branch is reachable. This is conservative syntactic provenance, not semantic influence or a correctness proof. Early returns, loops, chained comparisons and unsupported syntax are rejected; existing source/AST/step/depth limits remain. Calls listed can be possible rather than actual.

Targeted paired benchmark (six fixed templates with randomized identifiers and wiring): v0.39 supports 0/120 conditional examples, v0.40 supports and answers 120/120. The prior 120 straight-line examples were rerun against both versions: 120/120 correct each, with all original graph fields identical. 569/569 engineering tests pass (16 new). All five packaged checkpoints are byte-identical. No neural training, no independent runtime repairs or integration. These examples are not a broad intelligence benchmark. Infrastructure readiness estimate 78/100; independent development estimate 20/100, unchanged. Disposable system-Python installation produced the same example JSON as the source command. Real laptop and user-state migration not tested.

Example: `seth-native40 function-flow flow-example-v40.py.txt invoice`. Compare against the previous release with `python flow_demo40.py ../seth-native-v39/function_flow.py`. Evidence: `flow-benchmark-v40.json`, `flow-example-v40.json`, `installed-flow-v40.json`, `tests-v40.log`, `self-development-v40.json`.

---

# Seth Native v0.39: Multi-Function Value Flow

Adds `function-flow SOURCE ENTRY` for short detached Python teaching examples with cooperating functions. It statically follows positional argument binding, local aliases and reassignment, nested direct calls, returned operations and discarded results. The report contains a compact directed acyclic value graph with ownership, call sites, source lines and a source fingerprint. It does not run source, edit files, interpret arbitrary Python, analyze arbitrary projects or establish runtime correctness. Supports straight-line functions with scalar literals and four arithmetic operators; rejects unknown calls, dynamic features and unsupported signatures. Limits: 8192 source bytes, 512 AST nodes, 12 functions, 512 analysis steps and 12 call-stack levels. Reached recursion is rejected. Syntactic dependencies are not semantic influence: discarded expressions may still raise exceptions and operations may cancel inputs.

The targeted 120-question benchmark uses four generated multi-function templates with randomized names and wiring. v0.38 rejected all inputs; v0.39 correctly identified return provenance, owner and origin kind in all 120. This is a feature benchmark, not a held-out broad intelligence assessment. 553/553 engineering tests pass (ten new). All five packaged checkpoint files remain byte-identical to v0.38. No new neural training. Disposable system-Python installation reproduced the example report byte-for-byte. Overall intelligence is unmeasured. No independent runtime repairs or reviewed integration were demonstrated; readiness estimates remain 78/100 infrastructure and 20/100 genuine independence. Actual hardware and user-state migration not tested.

Example: `seth-native39 function-flow flow-example-v39.py.txt invoice`. Evidence: `flow-benchmark-v39.json`, `flow-example-v39.json`, `installed-flow-v39.json`, `tests-v39.log`, `self-development-v39.json`.

---

# Seth Native v0.38: Code Reading Experiment

This release adds two independent educational code-reading tools. `code-reading predict` uses a separate fine-tuned native checkpoint. `reading-trace` reports syntactic return-value provenance in a short straight-line standalone function, including aliases, reassignments, operations and direct helper calls (whose semantics remain unknown). Neither executes input code or changes projects. The static reader rejects unsupported constructs and does not infer complete runtime behavior.

The neural experiment used 4,800 generated training examples, 240 development examples, 500 optimizer updates (selected checkpoint at 300 updates), and 360 test questions. The three families share templates but use disjoint identifier pools and seeds. Before: 82/360; after: 88/360; random four-choice expectation: 90/360. The result is not compelling evidence of useful neural code-reading skill. The original two neural checkpoints are unchanged. The third checkpoint is experimental and is not used by the existing reasoning router. Separate training evidence: `reading-v38.json` and `reading-v38.log`.

The deterministic reader answers 360/360 additional same-template questions (different seed), with independent AST-label checks and tests for aliases, reassignment, dependency sharing and unsupported syntax. It is a small static tool, not a measure of general intelligence or autonomous development. No independent runtime repairs or automatic upgrade integration were implemented. The 78/100 infrastructure and 20/100 independent-development estimates remain unchanged. Actual hardware and user-state migration were not tested. Overall intelligence improvement: unmeasured.

Install from the extracted folder with `bash install.sh`; new commands: `seth-native38 reading-trace example.py` and `seth-native38 code-reading predict PROMPT`. The first accepts a short function file; the second predicts A/B/C/D using the experimental checkpoint. Reproduce neural training in a separate output file with `python code_reading.py train --base seed/best.pt --output experiment.pt --report experiment.json --steps 500`. The packaged model is not overwritten. Evidence: `self-development-v38.json`, `reading-v38.json`, `tests-v38.log`, `installed-trace-v38.json`, `installed-reading-v38.json`.

---

# Seth Native v0.37: Detached Test Adequacy Audit

Adds a read-only `calculation-audit` command for standalone scalar calculations. Supply a reference, up to 16 named alternative source strings, a test suite, and an explicit finite input domain. It checks that the test expectations match the reference, reports which supplied alternatives are detected by the suite and which are missed, and provides one outside-suite mismatch per alternative when present. Domain-equivalent alternatives are not counted as defects. Evaluates through the existing restricted interpreter, without arbitrary code execution, edits, automatic repair, or deployment. Domain and aggregate statement budgets apply. This is a finite-domain adequacy assessment of supplied alternatives, not a proof of correctness.

In the targeted example, two positive-input tests detect only one of four known defective alternatives. Adding two manually selected cases (negative and zero) detects all four; the fifth equivalent alternative is correctly excluded. Eleven domain inputs. Twelve new tests; 527/527 total pass. Isolated installation and installed command reproduced the source report. Four existing practice repairs continue to pass. Neural checkpoints unchanged. The broad coding benchmark and overall intelligence were not rerun. No independent runtime repair, live integration, real laptop or user-state migration was tested. Readiness estimates remain 78/100 infrastructure, 20/100 genuine independence; these are subjective engineering assessments, not validated scores.

Example: `seth-native37 calculation-audit audit-example/reference.py.txt audit-example/alternatives.json audit-example/original-suite.json audit-example/axes.json`. Evidence: `self-development-v37.json`, `audit-example/`, `tests-v37.log`, `installed-audit-v37.json`, `practice-v37.txt`. Install with `bash install.sh` from the extracted directory.

---

# Seth Native v0.36: Source Validation Reliability

Repairs a real defect in the bounded scalar and multi-statement validators: the AST parser accepted forbidden `__debug__` bindings even though Python compilation rejects them, and discarded type comments despite the supported grammar excluding them. Both validators now reject these bindings and parse type-comment metadata explicitly. Engine identifiers are versioned so new behavioral runs do not reuse old evaluator verdicts. Ordinary comments remain supported. This is a manually authored reliability correction, not an autonomous runtime repair. No generated Python execution, live modification or deployment was added.

Actual v0.35 versus v0.36 regression: four invalid Python examples and four unsupported type-comment examples all changed from accepted to rejected; four valid controls remain correct. 515/515 engineering tests pass (eight new). All four known detached practice repairs still pass 105/105 independent final checks. Disposable system-Python installation verified, with matching practice output and eight passing installed regression tests. Selected neural checkpoints unchanged. The general coding benchmark was not rerun; overall intelligence improvement is unmeasured. Autonomous runtime repair and upgrade integration remain unproven. Actual hardware and user-state migration were not tested.

Evidence: `self-development-v36.json`, `tests-v36.log`, `practice-v36.txt`, `installed-validity-v36.log`. Installation: extract and run `bash install.sh`; launcher `seth-native36`.

---

# Seth Native v0.35: Arithmetic Regrouping

The detached calculation constructor now optionally considers regrouping three-term arithmetic expressions, using a bounded set of operators within its existing search budgets. The previously unsolved storage-batch exercise is repaired by changing `total+n+2` to `total + n * 2`. The default installed `calculation-practice` enables regrouping; `--legacy` retains the previous exercise mode. The `calculation-propose` and `calculation-exercise` commands expose opt-in `--regroup`. No arbitrary code execution, live file changes, or deployment. Examples used for selection, held-out checks, and final domains remain disjoint. The four known practice exercises are now 4/4 solved, with 105/105 final oracle checks passing versus 73/105 in v0.34; these are targeted practice results, not a broad intelligence benchmark. All 507 engineering tests pass (eight new). Disposable installation verified and installed output matches source results. Packaged neural weights unchanged. The inherited coding benchmark of 393/398 was not rerun. Actual hardware, user-state migration, and independent repair of runtime software have not been tested. Overall intelligence improvement remains unmeasured. The legacy nine-stage infrastructure rating remains 78/100; it is not a measure of actual general self-upgrade ability.

Evidence: `practice-v35.txt`, `self-development-v35.json`, `tests-v35.log`, `installer-v35-result.json`.

---

# Seth Native v0.34: Visible Calculation Practice

New installed `seth-native34 calculation-practice` command runs four fixed detached arithmetic repair exercises, prints actual generated diffs, before/after checks, and explicit failure status. Use `--json` to obtain the complete reproducible evidence. The constructor and validator from v0.33 are unchanged. Fixed developer-written Python oracles independently check expected arithmetic outputs; no generated Python is executed, no project source is modified. Success requires both the existing detached domain review and agreement with the separate oracle. Fit, held-out and final inputs are disjoint. Three of four exercises pass, 73 of 105 final input checks (32 unsolved checks count as failures); storage_batches remains unsolved. The command intentionally returns exit status 1 because one exercise fails. This is a demonstration of bounded arithmetic construction, not independent development of Seth's own software. No current top-level functions in the inspected runtime matched the standalone calculation grammar.

499 engineering tests passed (five new). Disposable system-Python installation and installed practice verified. Neural weights unchanged. The earlier 393/398 coding result is inherited, not rerun for this demonstration release. No new broad intelligence benchmark; overall intelligence improvement unmeasured. Legacy infrastructure readiness remains 78/100; general autonomy has not been measured. No live integration, automatic changes, external connection, user-state migration or laptop performance test. See `practice-v34.txt`, `self-development-v34.json`, `installer-v34-result.json`, `tests-v34.log`.

---

# Seth Native v0.33: Detached Construction and Verification Exercise

Connects the v0.32 literal-range evaluator to the existing expression constructor through optional `--literal-loops`. Supported edits are one or two expression sites inside an otherwise unchanged standalone integer/boolean calculation, including loop bodies. The existing literal-range, AST, statement and bounded search limits apply. The new `calculation-exercise` command combines explicit fit examples, disjoint held-out examples and independent finite-domain review in one detached educational report. The reference and final domain are not passed to candidate selection; no retries occur after a held-out or final failure. The report includes the candidate, diff, hashes and final counts; it can be redirected to a JSON file for manual review. No live source edits, arbitrary code execution, autonomous self-modification, deployment, network connection or automatic ingestion into Waypoint memory.

Run `seth-native33 calculation-exercise baseline.py fit.json held.json reference.py axes.json --literal-loops --pair-limit 2048`. The axes file contains a JSON array of arrays. Fit and held-out specifications contain function and cases, as in earlier calculation examples. All three sets of inputs must be disjoint. `python exercise_demo33.py` reproduces the eight fixed loop fixtures from v0.32 with generated candidates rather than supplied corrections. 8/8 successful, 750/750 final checks passed (14/750 baseline matches, 736 improvements), one coordinated two-site correction. The constructor receives defective source and fit examples, not the finished correction. These are previously known targeted fixtures, not a blind broad intelligence benchmark. Final domain includes inputs disjoint from fit and held-out suites. References are developer-supplied and assumed correct. No claim of general software repair or independent diagnosis of Seth's own code.

494 automated tests passed (10 new); inherited coding benchmark 393/398 unchanged. Fresh isolated system-Python installation and installed exercise command verified, inputs unchanged. Seed neural weights unchanged. Audit scope remains 35 modules. 266,400 parameters per model, two native models, 11,600 cumulative training updates. Infrastructure readiness remains 78/100 on the legacy milestone rubric; full self-development is not established. Actual user-state migration, laptop performance and endurance untested. Overall intelligence improvement: unmeasured. Evidence: `self-development-v33.json`, `tests-v33.log`, `regression-v33.json`, `installer-v33-result.json`.

---

# Seth Native v0.32: Bounded Iterative Calculation Verification

The detached `calculation-review` command now supports an opt-in `--literal-loops` mode for standalone integer/boolean calculations with fixed `for` loops over literal ranges. Supports ascending/descending ranges, empty ranges, local accumulators, conditional branches, early returns and sequential loops. No arbitrary execution, dynamic range bounds, nested loops, break/continue, external calls, imports, filesystem/network access, live changes or deployment. Range arguments must be integer literals between -1024 and 1024; each loop has at most 32 iterations. The validator checks a static upper bound of 512 statement steps per function and 2 million combined domain statement steps. Existing source, AST, local-variable and finite-domain caps remain. New locals introduced only inside a loop are conservatively unavailable after the loop. The existing default review and candidate-construction paths retain their prior restrictions. The new mode evaluates independently supplied candidates, rather than generating loop repairs.

Targeted comparison on identical eight developer-supplied loop correction fixtures: actual v0.31 supports 0/8; v0.32 opt-in review matches all 8/8 within the specified domains. 1,428/1,428 candidate checks pass, versus 59/1,428 baseline calculation checks in the new evaluator. 1,369 improvements and zero observed regressions. The targeted fixture is not a general intelligence measure. 484/484 automated tests pass (14 new tests). Inherited coding benchmark 393/398 unchanged. Both selected native neural checkpoints and all packaged seed weights are byte-identical to v0.31. 266,400 parameters per model, 11,600 cumulative training updates, 192-byte context, no external AI models. Audit module count unchanged at 35. Isolated fresh install and installed review command passed; source files unchanged. User-state migration, actual laptop performance, energy consumption and endurance not tested. Self-development infrastructure readiness remains 78/100 under the same nine-stage rubric; construction and validation partial, integration pending. This is not a measured probability of autonomy.

Install with `bash install.sh` from the extracted directory; launcher `~/.local/bin/seth-native32`. Example: `seth-native32 calculation-review original.py candidate.py reference.py domain.json --literal-loops`. The domain JSON contains `function` and `axes`. Reproduce new reviews using `python loop_review32.py`; prior comparison using `python loop_review32.py /path/to/seth-native-v31`. Run `python regression32.py` and `python -m unittest discover -v`. Evidence: `self-development-v32.json`, `regression-v32.json`, `tests-v32.log`, `installer-v32-result.json`.

**Overall intelligence improvement over v0.31: Unmeasured.** No broad consistent held-out intelligence assessment performed; subsystem results are separate.

---

# Seth Native v0.31: Bounded Expression Recovery

The detached calculation proposal command now has an optional `--expression-fallback` route. When the existing single-site and optional two-site searches fail, the route can ask the existing bounded pure-expression synthesizer for an alternative final return expression in a standalone straight-line integer/boolean function (one to three parameters, assignments followed by a return). It preserves all prior statements and surrounding text. The entire proposed function is checked on fit examples before checking disjoint held-out examples once. A failing earlier assignment is not ignored. The existing synthesis limits are 60,000 enumerated attempts, 8,000 states and expression size 10, plus the synthesizer's existing directed-search probe limits. No calls, imports, loops, file/network access, Python execution, live source edits or automatic integration. An independently reviewed proposal is required. The fallback is opt-in; ordinary single-site and two-site searches are unchanged.

On the fixed six-problem v0.30 audit, rerun with the fallback disabled and enabled, the result improves from 4/6 to 5/6 solved; held-out case passes 80/130 to 105/130 (unsolved candidates counted as zero). Expanded domain checks increase from 1,344 to 1,785 out of 2,226 possible cases. All 441 new checks for the additional solved problem pass. The domains include earlier examples and are not wholly independent. One hard calculation remains unsolved (state budget). The new route may bypass redundant intermediate assignments, but does not remove them; it can be slower on hard problems. In one paired benchmark run, total search time was 1.384 s versus 2.253 s. No new broad held-out assessment of overall intelligence was performed.

470/470 automated tests pass, including nine new tests. The 398-problem inherited coding benchmark remains 393/398. Both selected original neural models remain unchanged: 266,400 parameters each, 11,600 cumulative training updates across training history, 192-byte context, no external AI models. Designated audit scope remains 35 modules. Isolated fresh installation and installed proposal command verified, with original input source unchanged. Actual user-state migration, laptop performance, energy consumption and endurance not tested. Development infrastructure readiness remains 78/100 under the existing rubric (six working foundations, two partial stages, one pending). No claim of autonomous architectural development or integration.

Install from the extracted directory with `bash install.sh`; launcher `~/.local/bin/seth-native31`. Optional arithmetic command: `seth-native31 calculation-propose original.py fit.json held.json --pair-limit 2048 --expression-fallback`. Reproduce: `python fallback_benchmark31.py`, `python regression31.py`, `python -m unittest discover -v`. Evidence: `self-development-v31.json`, `regression-v31.json`, `tests-v31.log`, `installer-v31-result.json`.

**Overall intelligence improvement over v0.30: Unmeasured.** Other capability measurements are separate.

---

# Seth Native v0.30: Coordinated Candidate Construction

The existing detached arithmetic repair command now accepts `--pair-limit 2048` to opt into bounded two-site expression search when its original single-site search cannot find a candidate. It scores single edits on fit examples only, retains at most 16 variants per expression site and 64 total, and tries ranked pairs at distinct sites. Source-byte offsets preserve unchanged text even when two sites are on one UTF-8 line. The default single-site route is preserved. Search limits are 512 single attempts and up to 2,048 pair attempts; duplicates and invalid candidates count against budgets. The first fit-matching candidate is selected before checking disjoint held-out examples, and failed held-out checks do not trigger further search. All candidates remain detached and require review. Standalone integer/boolean calculation functions only: no arbitrary Python execution, loops, imports, calls, filesystem/network access, automatic integration, or edits to live source.

Targeted 12-problem paired-repair fixture: actual v0.29 solved 1/12, v0.30 with pair mode solved 12/12, including the prior construction audit miss. Held-out passes 25/240 to 240/240 (no candidate counts as zero). Expanded finite-domain checks: 3,306/3,306; domain includes earlier examples, so not wholly independent. This fixture targets the new capability and is not a broad intelligence benchmark. A six-problem post-development audit solved 4/6; the other two remain unsolved. Single-site search is preferred whenever possible; additional search increases runtime for difficult problems. One paired workload measurement: 259.6 ms versus 578.0 ms, with unequal solved counts. Not a hardware or energy benchmark.

461/461 automated tests passed. Inherited 398-problem coding benchmark: 393/398 unchanged. Two homegrown neural models, 266,400 parameters per model, 11,600 cumulative training updates, 192-byte context; all packaged checkpoints byte-identical to v0.29. No new neural training. Designated audit module count remains 35; new tests and helper added to maintenance inventory. Fresh isolated installation and installed paired command passed; original file unchanged. Actual user-state migration, laptop performance and energy use untested. Self-development infrastructure readiness remains 78/100 under the previous rubric: six working foundations, two partial stages, one pending. This is not a probability or measured distance to independent development. No autonomous architectural modification or integration.

Install with `bash install.sh` from the extracted v0.30 release directory. Launcher `~/.local/bin/seth-native30`. Example: `seth-native30 calculation-propose original.py fit.json held.json --pair-limit 2048`. Reproduce with `python pair_demo30.py`, `python pair_audit30.py`, `python regression30.py`, and `python -m unittest discover -v`. The published benchmark JSON additionally records an exact prior-version cross-check performed against the separate v0.29 source tree. Evidence: `self-development-v30.json`, `pair-audit-v30.json`, `regression-v30.json`, `tests-v30.log`, `installer-v30-result.json`.

**Overall intelligence improvement over v0.29: Unmeasured.** No consistent broad held-out intelligence assessment has been run. Targeted construction scores, test counts, and throughput are separate metrics.

---

# Seth Native v0.29: Multi-statement Candidate Construction

The new `calculation-propose SOURCE FIT_JSON VALIDATION_JSON` command constructs detached, review-only corrections for standalone pure signed-64-bit integer and boolean calculations with local assignments, conditional branches and early returns. It enumerates bounded single-expression substitutions across statement sites, preserving the surrounding source text. The original calculation and explicit input/output fit cases are supplied by the user. The constructor receives no finished correction or reference source. It selects the first fitting candidate, then checks a disjoint held-out suite once, without retries based on held-out results. No arbitrary code execution, live edits, automatic application or deployment. Existing parsing restrictions remain: no calls, imports, loops, filesystem or network access, external state, or non-scalar values. Up to 512 candidate attempts and 128 cases per suite; unsupported inputs and exhausted searches are reported rather than treated as success. Correctness beyond the supplied examples is not guaranteed.

Targeted comparison on the 12 v0.28 multi-statement review fixtures: old direct repair supports 0/12; new construction produces 12/12 validated proposals. 340/340 disjoint held-out cases pass; 2,332/2,332 expanded finite-domain checks match the independent references, with no observed regressions. The expanded audit includes the fit and held-out inputs and is not wholly independent. These fixtures were used during development; they are not a generalization benchmark. A separate six-problem audit after finalizing the search solves five, with one multi-edit problem unsolved. See `construction-audit-v29.json`. The constructor never receives the finished reference implementations; the benchmark uses them only to generate examples and review results. Neither suite establishes general software repair.

451/451 automated tests pass (+15, +3.44% test count); inherited coding and synthesis benchmark 393/398 (98.74%) unchanged. Both packaged selected neural checkpoints byte-identical to v0.28. Native models: two, 266,400 parameters each, 11,600 cumulative training updates, 192-byte neural context; zero external AI models. Designated self-audit scope: 35 modules. Fresh isolated Linux installation and command verified; actual user-state migration, laptop performance, electricity consumption and endurance not tested. Self-development infrastructure readiness remains 78/100 under the same nine-stage rubric (six working, two partial, one pending). Candidate construction is still limited to detached, standalone scalar calculations, not autonomous architectural modification. Full software validation and live integration remain unfinished.

Install from the extracted v0.29 directory with `bash install.sh`. Launcher `~/.local/bin/seth-native29`. Each suite has `function` and `cases` keys; cases have `args` and `expected`. Fit and validation inputs must not overlap. Reproduce measurements with `python construction_demo29.py`, `python construction_audit29.py`, and `python regression29.py` from the release directory. Results: `self-development-v29.json`, `construction-audit-v29.json`, `regression-v29.json`, `tests-v29.log`, `installer-v29-result.json`.

**Release comparison:** candidate construction support 0/12 to 12/12 on the same targeted multi-statement tasks (relative percentage undefined; +100 percentage points in task success). Engineering test count +3.44%. General coding score change 0%. No validated overall intelligence or autonomous-development percentage exists.

---

# Seth Native v0.28: Multi-statement Calculation Review

This release expands the read-only behavioral workbench from a single return expression to standalone integer/boolean functions with local assignments, reassignment, nested conditional branches and early returns. Every path must return and every referenced local must be definitely assigned. The interpreter rejects calls, imports, loops, external state, unsupported signatures and other statements. Limits: 64 KiB source, 256 AST nodes, 16 combined parameter/local names, at most three parameters in finite-domain review, 4,096 input combinations. No Python source execution, live source changes or deployment. The existing single-expression repair engine remains unchanged.

Usage: `seth-native28 calculation-review baseline.py candidate.py reference.py domain.json`. Domain JSON contains `function` and `axes`. The independent reference is user-supplied. Reports include source hashes, pass counts, regressions, improvements and bounded counterexamples. Matching behavior is confined to the supplied domain and assumes the reference is correct. The command is installed by `bash install.sh`; use the new launcher `~/.local/bin/seth-native28`. New module and tests are included in the static self-audit and maintenance catalogs.

Fixed targeted benchmark (`python calculation_demo28.py`): old reviewer supports 0/12 multi-statement tasks; new reviewer supports and matches 12/12 developer-supplied corrections. Across 2,332 identical input combinations the defective originals pass 1,035 and corrections pass 2,332, with 1,297 improvements and zero observed regressions. This is verification, not automatic construction. The relative increase in supported review tasks is undefined because the old count is zero. Test count grows 420 to 436 (+3.81%); combined previous coding benchmark remains 393/398 (98.74%). Both neural checkpoints unchanged (266,400 parameters each, 11,600 cumulative updates, 192-byte context). Fresh isolated installation and CLI review verified; migration of actual user state, physical hardware performance and long-duration operation untested. Self-development infrastructure readiness remains 78/100 on the existing rubric (six working foundations, two partial and one pending); arbitrary candidate construction, full software validation and autonomous integration are not complete.

Evidence: `self-development-v28.json`, `regression-v28.json`, `tests-v28.log`, `installer-v28-result.json`. Previous releases follow.

---

# Seth Native v0.27: Collaborative Review Memory

The local handoff now has a return channel for manually supplied, non-executable review annotations. `self-feedback-ticket PLAN_ID SYMBOL` exports a fingerprinted archived handoff. `self-feedback-check TICKET_JSON REPLY_JSON` reconstructs the ticket from the local archive and validates all source anchors. `self-feedback-archive TICKET_JSON REPLY_JSON` explicitly archives matching annotations as unverified design notes, with exact revision links and a deduplicated checkpoint. Fingerprints are not signatures or proof of reviewer identity. Review notes are never interpreted as instructions or test results. No network connection, code execution, candidate application, or live integration is implemented. Notes may refer to historical revisions; use the existing plan-check command to assess live drift. Inspect excerpts before sharing externally.

The reply schema is illustrated by `feedback-reply-v27.json`: a ticket fingerprint, a list of up to 32 observations, questions or recommendations, and exact file/symbol/excerpt digest and line-range anchors. The included ticket and reply examples are from a disposable database; their numeric plan IDs are not portable to another database. Reproduce with `python feedback_demo27.py`.

Measured on the actual hardware.py memory_budget maintenance plan: one valid simulated reviewer note archived; all 14 deliberately invalid variations rejected; identical imports deduplicated; exact source evidence linked; live source unchanged; database integrity passed. This is a new supported workflow, not an actual ChatGPT conversation or a measure of claim accuracy. 420/420 automated tests passed vs 409/409 (+2.69% test count); 393/398 coding regression unchanged; 33 designated audit modules. Both selected neural checkpoints are byte-identical to v0.26 (266,400 parameters per model, 11,600 cumulative updates, 192-byte context). Fresh isolated system-Python installation and note import verified. Actual user-state migration, device performance, energy, endurance and autonomous repository repair remain unverified. Readiness remains 78/100 under the prior rubric; six working stages, two partial, one pending. No validated overall intelligence percentage exists.

Install from the unpacked v0.27 directory with `bash install.sh`; launcher `~/.local/bin/seth-native27`. Evidence: `tests-v27.log`, `regression-v27.json`, `self-development-v27.json`, `installer-v27-result.json`.

---

## Earlier releases

# Seth Native v0.26: Development Handoff

This release adds user-initiated, local, read-only maintenance evidence export for collaborative review. `self-handoff PLAN_ID SYMBOL --max-tests 8` produces JSON containing an exact archived top-level function (including decorators), related named test definitions and local helpers, line numbers, original revision identifiers and SHA-256 hashes. It reports omitted tests and unavailable source files. The output does not include the archived root path as metadata; the source itself may contain private information. Review excerpts before sharing. No connection to ChatGPT or any other service, automatic reply ingestion, execution, source editing or deployment is implemented. Static relationships are not runtime coverage. Full source and regression review are still required.

The full audit now includes 32 modules; maintenance plans also include the previously omitted v0.25 candidate-memory test and new v0.26 handoff tests. Earlier archived plans remain readable within their historical scope. Install from the unpacked v0.26 directory using `bash install.sh`. The launcher is `~/.local/bin/seth-native26`. The handoff works with an existing maintenance plan and unique top-level function name. Example: `self-handoff PLAN_ID memory_budget` (replace PLAN_ID with an actual plan knowledge ID). `self-plan-check` separately reports live drift. No live state is asserted by the handoff.

Measured on one actual v0.26 hardware.py maintenance plan: target and 28 related full source/test files total 154,596 bytes; focused handoff JSON 4,013 bytes (97.40% fewer bytes). Exact source excerpts total 863 bytes; one matching named test included. The comparison is against a full-file review transfer baseline, not an implemented v0.25 exporter, equal information, token count, latency or general intelligence. No test execution occurs during export. Reproduce with `python handoff_demo26.py`. See `handoff-example-v26.json`, `self-development-v26.json`, `tests-v26.log`, `regression-v26.json`, `installer-v26-result.json`.

409/409 tests passed (10 new), 393/398 prior coding benchmark retained, both packaged selected checkpoints byte-identical to v0.25, 266,400 parameters per model, 2 original models, 11,600 cumulative training steps, 192-byte context. Fresh isolated system-Python installation and handoff verified; migration of a user's actual state and trained weights was not tested. Existing user-trained weights are not automatically imported. Readiness rubric remains 78/100: six working infrastructure stages, two partial and one pending, equally weighted with half credit for partial stages. This is not a probability of independent self-development. General repository repair, direct AI communication, automatic integration, actual laptop performance, energy and endurance remain unverified or unimplemented.

---

## Earlier releases

# Seth Native v0.25: Remembered Solutions

Successful working-domain arithmetic candidates are now retained alongside their learned examples. On an exact exercise match, `arithmetic-learn` retrieves the candidate instead of repeating synthesis. The original signature, working examples and complete learning domain are rechecked before a fresh, disjoint final review. No final verdict is cached or used to select a candidate. Memory records are content-hashed and bound to the existing exercise identity. Old v0.24 example-only records remain readable and continue to use the earlier search path; they are not silently rewritten. No live source edits, deployment or execution of generated Python.

| Measure | v0.24 | v0.25 |
|---|---:|---:|
| Automated tests | 389 | 399 |
| Coding benchmark | 393/398 | 393/398 |
| Corrective exercises solved | 10/13 | 10/13 |
| Candidate search calls on ten repeated successful exercises | 10 | 0 |
| Sum of per-task median warm runtime | 156.52 ms | 40.47 ms |
| Final cases passed across ten successful exercises | 1520/1520 | 1520/1520 |

Throughput increased 286.73% on this exact repeat-task workload (74.14% less elapsed time), nine paired timings per successful task, alternating order. The comparison loads v0.24's memory module with the unchanged default lesson engine behavior; measurements include memory access and fresh verification. Three harder exercises remain unsolved. No neural training or model changes. Isolated installation, backward compatibility, proposal reproduction and database integrity passed. Actual laptop energy, endurance and arbitrary software development remain unverified.

Self-development readiness: 6 working foundations, 2 partial, 1 pending. Equal-weight rubric (working=1, partial=0.5, pending=0) gives 7/9 or 77.8/100 for the defined infrastructure checklist, unchanged since v0.24; not an estimate of general autonomous capability or probability of completion. Candidate construction and validation remain bounded to standalone arithmetic; integration remains pending.

Install: `unzip Seth-Native-v0.25.zip`, `cd seth-native-v25`, `bash install.sh`. Commands remain `arithmetic-learn` and `arithmetic-proposal-check` with the same arguments. New evidence: `self-development-v25.json`, `regression-v25.json`, `installer-v25-result.json`, `tests-v25.log`. Reproduce the comparison with `python candidate_demo25.py ../seth-native-v24/lesson_memory.py`.

---

# Seth Native v0.24: Persistent Corrective Experience

The new `arithmetic-learn` command connects the v0.23 bounded arithmetic lesson engine to the existing canonical Waypoint database. Learning examples are keyed by the exact source and reference hashes, seed, learning domain, round budget and engine version. A subsequent matching exercise retrieves the examples automatically, validates them against the independently supplied reference, and performs a fresh final-domain check. Only learning-domain success determines lesson retention; final results are not fed into learning. Identical lessons and checkpoints are reused. The new `arithmetic-proposal-check` command independently reproduces a detached review package from the supplied original calculation, reference and specified domains. The fingerprint detects changes but is not a signature or authorization. Both commands are restricted to the existing standalone bounded integer/boolean expression interpreter. Neither executes source, applies a patch, modifies a live project, changes permissions, or deploys code.

## Verified results

| Measure | v0.23 | v0.24 |
|---|---:|---:|
| Full coding/synthesis benchmark | 393/398 | 393/398 |
| Targeted corrective exercises | 10/13 | 10/13 |
| Search rounds for ten successful repeat exercises | 20 | 10 |
| Sum of per-task median runtime on those exercises | 140.78 ms | 152.77 ms |
| Automatic matching lesson retrievals | 0/10 | 10/10 |
| Automated engineering tests | 369 | 389 |

The benchmark uses identical original seeds, with an already populated v0.24 memory. The prior version can achieve the same round reduction when the user manually resupplies the learned examples. Five paired timings per successful task, including database and proposal overhead for v0.24. Actual throughput change: -7.84%. The database adds overhead for these small tasks; the 50% round reduction is not a wall-time gain. Three exercises still fail. Ten lesson records and ten checkpoints are retained; integrity passed. No new neural training; the selected neural checkpoints are unchanged. 31 designated audit modules. Isolated install and migration verified; the real laptop and locally trained model migration, energy and endurance, arbitrary software repair and live integration remain unverified.

## Usage

```bash
unzip Seth-Native-v0.24.zip
cd seth-native-v24
bash install.sh
~/.local/bin/seth-native24 arithmetic-learn lesson-example/baseline.py.txt lesson-example/reference.py.txt lesson-example/seed.json lesson-example/domains.json
~/.local/bin/seth-native24 arithmetic-proposal-check lesson-example/proposal-v24.json lesson-example/baseline.py.txt lesson-example/reference.py.txt lesson-example/domains.json
```

Evidence: `self-development-v24.json`, `regression-v24.json`, `installer-v24-result.json`, `tests-v24.log`. Reproduce the targeted benchmark with `python lesson_demo24.py`. The development pipeline remains six working foundations, two partial stages (construction and validation) and one pending stage (live integration). The new detached package check is a review-stage milestone, not automatic self-modification.

## Release comparison

**50% fewer synthesis/repair rounds for ten repeat exercises with automatic retrieval (20 to 10); no gain in the overall coding score.** Test count +5.42%. No validated overall intelligence or self-development percentage exists.

---

# Seth Native v0.23: Counterexample Lessons

This release adds a **bounded arithmetic exercise feedback loop**, not autonomous self-modification. `arithmetic-lesson` takes a standalone supported calculation, independently authored reference, explicit seed examples, and disjoint learning and final domains. It tries a candidate using the seed, collects up to 12 counterexamples per round from the learning domain, and adds them to its next search. Up to six rounds (default four), 128 accumulated fit cases, and 4,096 tuples per domain are allowed. The separate final domain is evaluated only once, after selection, and is never fed back into search. The reference must be correct; the report cannot establish that. A missing candidate, exhausted budget, mismatch, or reference error is not an improvement. All operations use the existing bounded integer/boolean expression interpreter, not execution of Python source. No live edits, self-rewriting, deployment, or automatic permission changes. The learned suite is reusable data in the JSON report; saving or reusing it between sessions is explicitly user-directed, not automatic neural training or Waypoint ingestion.

## Measured results

| Metric | v0.22 one-shot | v0.23 feedback |
|---|---:|---:|
| Fully solved targeted tasks | 0/13 | 10/13 |
| Matching final input tuples | 1,015/1,976 | 1,520/1,976 |
| Relative passing-case improvement | — | +49.75% |
| Previous coding benchmark | 393/398 | 393/398 |
| Automated tests | 355 | 369 |

The targeted synthetic benchmark includes ten simpler conditional expressions and three harder ones that exceeded the search capability. Missing candidates score zero. Both methods start with the same positive-only seed and use the identical 152 final tuples per task. The older method uses a small disjoint initial validation suite and one final domain review; the new one additionally uses an explicitly supplied reference and 121 learning tuples to revise its candidates. This is a comparison of workflows with additional learning information, not identical-information neural performance. All ten successful tasks matched the final domain; reusing each saved learned suite from those tasks reduced its two search rounds to one (not a wall-time claim). No percentage measures general intelligence or complete autonomy. Both original model checkpoints are byte-identical to v0.22.

## Installation and reproducible example

```bash
unzip Seth-Native-v0.23.zip
cd seth-native-v23
bash install.sh
~/.local/bin/seth-native23 arithmetic-lesson lesson-example/baseline.py.txt lesson-example/reference.py.txt lesson-example/seed.json lesson-example/domains.json
```

The example report and reusable lesson are in `lesson-example/report.json` and `lesson-example/learned-suite.json`. Replace the seed argument with the learned suite to replay the arithmetic exercise. Review the candidate and reference; neither successful validation nor a saved report authorizes deployment. The new command writes JSON to stdout and does not alter source or database. The self-audit scope now includes 30 designated modules. Isolated v0.22/v0.23 system-Python installations, the new command, audit creation and SQLite integrity were checked; migration of the user's real data, laptop performance, power consumption, independent repository repair, long-running operation and autonomous integration remain unverified. The existing neural context remains 192 bytes and no neural training occurred. Inherited database resource warnings may remain.

Evidence: `self-development-v23.json`, `regression-v23.json`, `installer-v23-result.json`, `tests-v23.log`. Reproduce the targeted benchmark with `python lesson_demo23.py`.

---

# Seth Native v0.22: Finite-Domain Verification and Review

This release expands the validation stage of the existing review-only arithmetic repair workbench. Given a separately supplied reference function and explicit finite input axes, `repair-review` compares an original calculation and a proposed correction on every combination (up to 4,096 per review). `work-repair-review` reads a previously archived arithmetic repair candidate with exact source-revision and content-hash checks. Both commands produce deterministic JSON review documents containing source bodies, hashes, a textual diff, domain axes, counts, and up to 16 counterexamples. Neither command edits source, executes Python source, authorizes changes, integrates repairs, or modifies the database. Archive currency means current indexed evidence, not live disk verification. The reference must be independently reviewed; agreement with a wrong reference is not proof of correctness. Errors from the reference invalidate the result. Exact boolean versus integer types are distinguished.

## Results

- All 24 earlier arithmetic repair tasks matched their separately authored references on every tuple of the domain [-7,7] for each parameter: 13,590/13,590 checks, zero observed regressions.
- The earlier validation workload had 1,536 held-out cases. The additional finite-domain review checks 13,590 combinations, 8.8477 times the count (+784.77%). These are different inputs, not an accuracy or speed comparison. The earlier held-out suites remain useful and are not replaced.
- In eight deliberately biased positive-only example scenarios, v0.21 accepted all eight incomplete candidate algorithms; v0.22's additional domain and supplied reference revealed all eight mismatches. This is a targeted demonstration of blind spots, not representative bug-detection performance.
- 355/355 automated tests passed (16 new); prior combined coding regression: 393/398, unchanged. Both original neural checkpoints are unchanged. Isolated v0.21-to-v0.22 system-Python installation successfully reviewed a pre-existing archived candidate over 225 tuples; source unchanged and database integrity passed.

## Usage

```bash
unzip Seth-Native-v0.22.zip
cd seth-native-v22
bash install.sh
~/.local/bin/seth-native22 info
```

For ordinary standalone integer/boolean calculation functions only, supply an independent reference with the same function name and arity, and a domain JSON such as `{"function":"f","axes":[[-1,0,1],[-1,0,1]]}`. Each axis must contain 1–128 distinct signed 64-bit integer or boolean values; 1–3 axes; no more than 4096 tuples. All bodies must satisfy the existing bounded expression interpreter. The report is a review document, not an executable patch or approval.

```bash
~/.local/bin/seth-native22 repair-review baseline.py candidate.py reference.py domain.json
~/.local/bin/seth-native22 work-repair-review CANDIDATE_ID reference.py domain.json
```

Evidence: `self-development-v22.json`, `regression-v22.json`, `installer-v22-result.json`, `tests-v22.log`. Reproduce the synthetic experiment with `python review_demo22.py`. The new audit includes 29 designated modules and 24 test files. No new neural training, live integration, automatic self-modification, arbitrary repository repair, laptop benchmark, energy measurement, or endurance testing was performed. Existing user-trained checkpoints are not automatically imported.

---

# Seth Native v0.21: Reviewable Arithmetic Repair

This release extends existing bounded synthesis to completed but defective standalone calculation functions. The new `repair-propose` command reads a single supported Python function and two explicit, disjoint input/output suites. It checks the baseline, attempts deterministic single-node substitutions (operators, integer constants, parameter names), and falls back to existing bounded synthesis when needed. The first search-fitting candidate is selected before validation; validation is not used to select or retry. An already search-fitting baseline is reported without a change, even if the held-out suite fails. No source code is executed or edited. The diff preserves the bytes outside the replaced return expression; formatting and comments inside that expression may change.

`work-repair` archives a proposal in the existing workbench using a current indexed standalone Python work item, attaching both behavioral suites and exact source-revision provenance. Failed validation is recorded as failure, not approval. Repeated identical candidate records are reused. No automatic patch application, self-rewriting, deployment, or permission changes are provided. This is not general repository repair or unattended self-development.

## Measured results

| Measure | Result |
|---|---:|
| Deliberately defective calculation functions | 24 |
| v0.20 direct synthesis on completed source | 24 rejected (unfinished return required) |
| v0.20 with manual return blanking | 24/24 validated |
| v0.21 repair of completed source | 24/24 validated |
| Localized corrections / synthesis fallback | 17 / 7 |
| Held-out cases before correction | 475/1536 |
| Held-out cases after correction | 1536/1536 |
| Observed held-out regressions | 0 |
| Median runtime, previous manually prepared synthesis | 198.427 ms |
| Median runtime, new repair | 140.812 ms |
| Runtime reduction | 29.04% |

The 223.37% relative increase in passing held-out cases compares the intentionally defective calculation bodies with their proposed corrections, **not** the two Seth releases. The release-focus comparison is 29.04% lower median runtime on the same 24 tasks, with 24/24 validated in both methods when the older method receives manually blanked input. Nine alternating paired warm runs; old method excludes human preparation time. These are targeted synthetic calculations, not a representative corpus of real bugs. Neither neural checkpoint changed. The existing 398-problem coding regression remains 393/398. Automated tests: 339/339 (17 new). The isolated installer test verified a v0.20 plan is readable, a new audit runs, a proposal archives both suites, the working file stays unchanged, and database integrity passes. The user's actual laptop, power use, locally trained checkpoints, and long-duration operation remain untested. The new system does not repair arbitrary multi-function modules or PenguDroid, and does not integrate changes to Seth himself. Inherited resource warnings remain possible.

## Installation and usage

```bash
unzip Seth-Native-v0.21.zip
cd seth-native-v21
bash install.sh
~/.local/bin/seth-native21 info
```

```bash
~/.local/bin/seth-native21 repair-propose calculation.py fit.json validation.json
~/.local/bin/seth-native21 work-repair ITEM_ID fit.json validation.json
```

Use independent expected results. JSON format: `{"function":"total","cases":[{"args":[2,3],"expected":5}]}`. Fit and validation arguments must be disjoint. Both commands are proposal/review tools only.

Evidence: `self-development-v21.json`, `regression-v21.json`, `installer-v21-result.json`, `tests-v21.log`. The targeted experiment can be reproduced with `python repair_demo21.py` (timing varies by environment).

---

## Historical v0.20 — Verification Intelligence

This release adds a developer-supervised function-level verification map over archived maintenance plans. It narrows the initial inspection queue while retaining the broad regression review set. It does not execute tests, write code, change permissions, deploy software, or authorize test exclusions.

## New capabilities

- `self-verify KNOWLEDGE_ID [--symbol FUNCTION]` reads exact archived source and test revisions from an existing maintenance plan, including v0.19 plans. It validates digests and evidence links in a read-only SQLite transaction. It lists unique top-level function names, named test definitions, direct syntactic call hints, and same-file helper call paths with archived line numbers and revision IDs. Direct hints rank before indirect ones. Unmatched related test definitions remain visible; ambiguous definitions and unavailable/invalid sources are reported. For a specific symbol, the user must specify a unique top-level function from the archived target.
- The new full audit includes 27 designated computational modules; the installer includes 22 designated test files and 6 helpers. Older plans and audit records remain readable.
- The report is an archived observation, not live-file verification. Use the existing plan check separately to inspect live drift. Aliases may be rebound; fixtures, inherited methods, runtime dispatch, nested functions, lambda bodies and cross-file helper paths are not resolved by this mapper. A syntactic call hint is not evidence that a test ran, exercises an assertion for the symbol, or passes. Test definitions may not be discoverable in a particular test runner. Do not omit regression tests based on this map.

## Verified measurements

| Metric | Coarse file-level review | Function-level initial shortlist |
|---|---:|---:|
| Summed review items across 120 matched functions, same v0.20 tree | 27,957 | 701 |
| `hardware.memory_budget` example, same v0.20 tree | 322 | 1 |

The 120 matched symbols represent 120/218 unique top-level functions. The other 98 did not have recognized syntactic call hints; that is not a claim they are untested. The summed workload counts repeat cases across distinct function review tasks; these are not 27,957 unique tests. The comparison is a static initial-review shortlist reduction of **97.49%**, not measured human review time, runtime coverage, execution savings, or general intelligence. Median report duration across 27 different module reports in the development environment was approximately 71.10 ms. All 322 automated tests passed, including 15 new tests. The separate 398-problem regression benchmark remained 393/398. Both selected neural weights remain byte-identical to v0.19.

An isolated installation of v0.19 followed by v0.20 confirmed that the new report reads old and new maintenance plans and that the shared database passes integrity verification. This does not test the user's actual database, laptop power draw, multi-day endurance, general autonomous coding, self-modification or PenguDroid repair. Locally trained weights are not automatically imported into the new version's training directories. Inherited SQLite resource warnings may remain.

Evidence: `self-development-v20.json`, `regression-v20.json`, `installer-v20-result.json`, `tests-v20.log`. Reproduce the static workload benchmark with `python verification_demo20.py` from the unpacked source folder.

## Installation

```bash
unzip Seth-Native-v0.20.zip
cd seth-native-v20
bash install.sh
~/.local/bin/seth-native20 info
```

Use the actual IDs reported by the existing `self-audit-full` and `self-plan` commands:

```bash
~/.local/bin/seth-native20 self-verify KNOWLEDGE_ID --symbol memory_budget
```

---

## Historical v0.19 — Development Impact Planning

This release connects computational self-audits to actionable, revision-bound maintenance plans. It is a developer-supervised review system, not automatic self-modification, arbitrary test execution, permission acquisition, or automatic deployment.

## New capabilities

- `self-audit-full` now includes 26 designated source modules, including `self_plan.py`. A distinct scope identifier preserves old audit records. The installer also includes 21 designated test files and six benchmark/test helper files for static inspection (not automatic execution).
- `self-plan AUDIT_ID MODULE.py` requires a complete current-scope audit and verifies the live observed source digests against that audit before creating a plan. It links target-specific review hints, transitive static import paths, and related test files to exact source revisions, including all available test/helper source bodies. Plans reuse canonical content and identical plans reuse their existing knowledge record. A new plan records an expanding checkpoint.
- `self-plan-check KNOWLEDGE_ID` validates the archived evidence digests and revision links and compares the designated live files. Changed, missing, or newly appeared files make the plan stale; unavailable or unparseable files are flagged as incomplete. This command writes nothing to the source or database.
- `self-plan-review KNOWLEDGE_ID LATER_AUDIT_ID` compares a subsequent complete audit of the same source root and scope to the plan baseline. It reports the target's structural changes, other changed modules, live candidate drift, and test/helper drift. It does not approve, apply or run proposed code. Full regression review remains required.

## Verified measurements

| Measure | Baseline | New |
|---|---:|---:|
| Static module dependency relationships on the exact v0.18 25-module tree | 74 direct pairs | 306 reachable pairs |
| Module-to-test links on the same v0.19 26-module/21-test tree | 82 direct-only matches | 330 transitive matches |
| Designated self-audit modules | 25 | 26 |
| Automated tests | 285 | 307 |
| Combined coding benchmark | 393/398 | 393/398 |

**Measured release-focus improvement: +313.51% in static dependency reach (74 direct pairs versus 306 transitive pairs, same v0.18 source tree).** This is a difference in the reach of static analysis, not an increase in actual dependency count, verified test coverage, autonomous development success, or general intelligence. The separate module-to-test comparison improves +302.44% against a direct-import-only heuristic; v0.18 did not have a test selector. On the new tree, hardware.py has two directly importing test files and 21 statically reachable test files; this is a conservative broad set, not proof that those tests exercise the target. The demo detected comment-only edits, an extra changed module and changed test file, reused an identical plan, and passed database integrity checks. The isolated v0.18-to-v0.19 installation preserved audit history and archived 53 designated source/test/helper files. The planner never ran a test; the 307-test suite and coding benchmark were separately executed by the developer in the development environment.

See `self-development-v19.json`, `regression-v19.json`, `installer-v19-result.json` and `tests-v19.log`. Both packaged neural checkpoints are byte-identical to v0.18. Existing user-trained checkpoints are not automatically imported. No actual laptop, energy measurement, multi-day endurance, or autonomous PenguDroid repair was tested. Static import analysis does not resolve all dynamic imports, external dependencies, runtime call paths, test fixture data or execution behavior. Live file observations are sequential, not atomic filesystem snapshots; full review and regression remain necessary. Existing inherited warnings may remain.

## Install

```bash
unzip Seth-Native-v0.19.zip
cd seth-native-v19
bash install.sh
~/.local/bin/seth-native19 info
~/.local/bin/seth-native19 self-audit-full
```

Use the actual audit and knowledge IDs from the output, not example IDs blindly:

```bash
~/.local/bin/seth-native19 self-plan AUDIT_ID hardware.py
~/.local/bin/seth-native19 self-plan-check KNOWLEDGE_ID
~/.local/bin/seth-native19 self-plan-review KNOWLEDGE_ID LATER_AUDIT_ID
```

Historical documentation follows.

---

## Historical v0.18 — Development Dossier

This release expands developer-supervised software maintenance. It does not modify its own software, run audited code, authorize access, or install proposed changes automatically.

## Self-development improvements

- `self-audit-full` archives 25 designated installed source modules in five categories: neural runtime, reasoning/evaluation, knowledge/evidence, development workflow, and hardware/configuration. The legacy eight-module `self-audit` remains available. Separate scope identifiers preserve historical comparison compatibility. Both scopes share canonical source bodies and cached analysis.
- `self-dossier AUDIT_ID` provides a read-only report with archived source revisions, category counts, static import relationships, direct importer counts and review decisions applicable to exact source revisions. The report includes reviews associated with the selected or earlier audits of the same root, as recorded at report time. A review is not proof of correctness or authorization to deploy a change.
- `self-delta BEFORE AFTER` compares archived modules and function AST fingerprints, independent of source line positions. It distinguishes identical source, matching parsed module ASTs, changed ASTs, added/removed functions, ambiguous names, parse errors and differences in module scope. It does not assert behavioral equivalence. Import links are static hints, not a complete runtime dependency graph. Reports use existing canonical storage and a read-only transaction; they do not execute or change source code.

## Verified results

Both audit scopes ran on the same disposable v0.18 source tree:

| Measure | Legacy audit | Expanded audit |
|---|---:|---:|
| Designated modules reviewed | 8 | 25 |
| Function definitions examined | 72 | 261 |
| Maintainability review hints | 10 | 44 |
| Existing coding and synthesis benchmark | 393/398 (v0.17) | 393/398 (rerun v0.18) |
| Automated tests | 266 | 285 |

The expanded report identifies 74 static import relationships. A repeated audit reused all 25 cached analyses and did not create a duplicate audit; median repeat audit duration was 3.42 ms across nine runs in the development environment. The demo also verifies a comment-only change, an added function, restoration of the previous canonical revision, Atlas history and database integrity. All source edits were made to a disposable demonstration copy. See `self-development-v18.json` and `regression-v18.json`.

**Measured release improvement: +212.5% relative audit-module coverage (8 → 25 on the same 25-module scope).** This is a maintenance-coverage proxy, not a general intelligence metric. Coding accuracy remains 393/398 (0% change). Test count grew from 266 to 285; test count alone does not measure capability.

## Install

```bash
unzip Seth-Native-v0.18.zip
cd seth-native-v18
bash install.sh
~/.local/bin/seth-native18 info
~/.local/bin/seth-native18 self-audit-full
~/.local/bin/seth-native18 self-history
# Use the actual audit IDs from self-history:
~/.local/bin/seth-native18 self-dossier 1
~/.local/bin/seth-native18 self-delta 1 2
```

285 tests passed (266 inherited, 19 new); isolated system-Python installation from v0.17 to v0.18 preserved both audit histories in a shared database and verified the new commands and integrity. The packaged neural weights are unchanged. Separately trained local checkpoints are not automatically imported into the new release directories. The test suite still emits inherited SQLite resource warnings. No live laptop test, autonomous self-modification, PenguDroid repair, power benchmark, network installer test, or multi-day endurance test was performed. The maintenance scope deliberately excludes benchmark/test scripts and arbitrary files.

Historical documentation follows.

---

## Historical v0.17 — Structured Synthesis

This release improves bounded arithmetic and boolean problem-solving without changing either neural checkpoint. It does not add arbitrary execution, self-modification, or new hardware permissions.

## Changes

- Search conditional expressions by matching their branches to the required output subsets. Memoize both successful and unsuccessful branch lookups against finalized search levels. This avoids repeatedly scanning the same candidates.
- Infer possible multiplication operands from required outputs, including zero-valued factors, using a bounded projection cache. Preserve signed 64-bit behavior and independently evaluate every selected expression.
- Increase the default and maximum expression-size budget from 7 to 10; existing smaller explicit budgets remain supported. The old maximum-size validation test now checks 11 rather than 8. Enumeration, retained-state, branch-probe and directed-probe limits remain bounded. Search does not guarantee a globally smallest expression.
- Existing workbench integration records the new synthesis-engine version and retains separate fit and validation evidence. Validation does not choose or repair the candidate. No source files are modified.

## Measured results

| Suite | v0.16 | v0.17 |
|---|---:|---:|
| Existing coding benchmark | 337/342 (previously measured) | 337/342 (rerun) |
| Original synthesis suite | 40/40 | 40/40 |
| Extended conditional and arithmetic suite | 2/16 | 16/16 |
| Combined task count | 379/398 | 393/398 |

Original 40 synthesis problems: 2.833s → 0.233s in one paired run (12.18x). Enumerated attempts: 202,462 → 14,440 (92.87% fewer). Extended suite: 8.075s → 0.217s, but the earlier version mostly failed, so this is not a like-for-like latency comparison. See comparison-v17.json. Both versions received identical fit and disjoint validation examples. Extended families intentionally target the upgrade; mixed-zero boundary examples were added during benchmark development. These are synthetic tasks, not a general intelligence test. Timing is not a laptop or electricity measurement.

**Measured overall release improvement: +3.69% relative across 398 benchmark tasks (379 → 393); synthesis-only improvement +33.33% (42 → 56 out of 56).**

## Install

```bash
unzip Seth-Native-v0.17.zip
cd seth-native-v17
bash install.sh
~/.local/bin/seth-native17 info
~/.local/bin/seth-native17 synthesize $'def measure(x,y):\n    return ' example-fit.json --validation example-validation.json
```

266 automated tests pass, including eight additional test methods. Isolated system-Python installation and installed synthesis passed. All packaged model weight files are byte-identical to v0.16. Existing shared database paths are unchanged; this release did not test a real user database migration. The installer creates separate v0.17 model directories and does not import separately trained local weights. Network installation, actual ThinkPad power/performance, arbitrary project repair and multi-day operation are unverified. Existing SQLite resource warnings remain.

Historical documentation follows.

---

## Historical v0.16 — Constructive Intelligence

Seth can now synthesize small pure integer/boolean Python return expressions from explicit input/output examples, without an existing reference implementation or a pretrained external model. Both original neural checkpoints are unchanged; this adds an algorithmic reasoning method to the existing native system, not new neural training.

## Upgrade: example-driven synthesis

- `synthesis.py` searches a bounded expression grammar using observational equivalence, typed result vectors, goal-directed arithmetic joins and conditional branch coverage. It handles up to three parameters, signed 64-bit integer and boolean values, and a fixed set of arithmetic/comparison/conditional operations. Default limits are 60,000 enumerated candidate attempts, 8,000 retained states, expression cost 7, and 150,000 conditional branch probes. Goal-directed probes are counted separately. The configurable limits are capped. The search is incomplete and can return no candidate; it does not guarantee a minimum-size solution.
- It chooses a candidate only from supplied fit examples. Optional independent validation has disjoint argument tuples and is evaluated only after selection. Failed validation is reported, never converted into success. The independent existing bounded AST evaluator checks the result; no Python source is executed, no external calls or live source edits occur. Matching finite examples is not proof of correctness beyond those examples.
- `work-synthesize` archives the candidate through the existing workbench with its exact indexed base revision and suite hashes. Separate behavior records archive the canonical fit/validation suites, results and checkpoint links. The existing Atlas and Wiki can show these records. Repeated invocations reuse identical archived records. Candidate and behavioral records commit in separate existing transactions; if interrupted, rerun to finish missing evaluations. No autonomous application or modification of Seth's own code is implemented.

## Verified results

| Evaluation | v0.15 | v0.16 |
|---|---:|---:|
| Previously established 342-problem coding suite | 337/342 | 337/342 |
| 40 new example-driven tasks (development benchmark) | 2/40 | 40/40 |
| Combined release comparison | 339/382 | 377/382 |
| Additional separate post-freeze synthesis audit | Not measured | 11/12 |

The new 40-task benchmark contains 20 small synthetic expression families, each with 24 or more fit inputs and 48 separate audit inputs (1,920 audit cases). The baseline tries unchanged v0.15 neural completion with a plain function signature and with a prefix of three examples, choosing the better fit score; the new search uses the complete fit suite. No reference source is supplied. The development benchmark was used to improve search coverage, but independent audit inputs are not used by the search to choose candidates. The additional audit uses 12 newly authored tasks in the same grammar, 28 fit and 64 audit cases each, with no subsequent changes to search logic. It is not an external benchmark or a general intelligence test. The one failure is reported as no candidate.

**Overall measured improvement: +11.21% relative**, 339 → 377 successes across the combined 382-task release comparison (+9.95 percentage points). The new capability alone improved 2 → 40 solved tasks (20x, +1,900% relative). These compare workflows with different ways of consuming examples, not equal-context neural models. The original 342 tasks use exact expression agreement; the new 40 use full fit and audit behavior. Combining them gives a descriptive task-count comparison, not an overall intelligence score.

Timing tradeoff: the neural baseline consumed 0.414 seconds for its 40-task two-prompt evaluation; synthesis took 2.936 seconds for its 40 tasks including fit and audit checks. New synthesis is slower in total but solves many more of these tasks; timing is not a laptop power measurement. Pure synthesis does not import PyTorch. See `synthesis-v16.json`, `synthesis-audit-v16.json`, `regression-v16.json`, `synthesis-installed-demo.json`.

## Install and use

```bash
unzip Seth-Native-v0.16.zip
cd seth-native-v16
bash install.sh
~/.local/bin/seth-native16 info
```

Example file `example-fit.json` and independent `example-validation.json` are included. From the extracted package:

```bash
~/.local/bin/seth-native16 synthesize $'def measure(x,y):\n    return ' example-fit.json --validation example-validation.json
```

The workbench variant requires an existing current Python work item containing exactly one unfinished return expression:

```bash
~/.local/bin/seth-native16 work-synthesize 1 example-fit.json --validation example-validation.json
```

Use the actual work item ID; the function name and argument count must match. The live project is never edited. Earlier installed versions and the shared database are preserved. Packaged seeds initialize the new model directories; separately retrained local v0.15 weights are not automatically copied.

## Verification and limits

258/258 automated tests passed, including 235 inherited and 23 new. The original 342-task suite was rerun and reproduced 337 correct answers. An isolated system-Python installation upgraded an actual v0.15 test database, archived `x * x + y * y` with 49 fit and 16 independent audit cases, and verified the Atlas and database integrity while the original file remained unchanged. Both selected neural checkpoint files match the previous release. The inherited SQLite resource warnings remain. No network installer test, live laptop measurements, arbitrary repository execution, autonomous PenguDroid repair, unrestricted self-modification, or multi-day endurance test was performed.

Historical documentation follows.

---

## Historical v0.15 — Precision Refinement

This release refines the existing cognitive and development architecture without training new weights. Both homegrown neural checkpoints and their training histories are byte-identical to v0.14: 266,400 parameters per model, general checkpoint at 10,100 updates, specialist selected at 11,450, latest at 11,600, 192-byte neural context. No external AI model is required.

## Current upgrade

- `reference_transfer.py` implements explicit, bounded AST reference adaptation: simultaneous parameter substitution, nested arithmetic, comparisons, conditions, common builtin-call names, selected method-call names, indexing and slicing. It rejects unknown names, unsupported bindings, ambiguous references, incompatible signatures, shadowed builtins and excessive input/output sizes. It never evaluates the expression. Global bindings, object types and the user's desired semantics are not established by static adaptation; source retrieval may normalize signatures.
- The existing neural `adaptive complete` and `adaptive topic` remain available, with unchanged model output. `adaptive resolve` and `adaptive resolve-topic` explicitly request reference adaptation instead of neural inference; unsupported cases produce a reason and no completion. The direct transfer path does not load PyTorch or require its neural context. The compact pair protocol requires the reference on one line; topic mode also accepts simple standalone return placeholders.
- `work-resolve` connects this method to the existing development workbench. It archives a separately attributed symbolic candidate with its base/reference revision IDs, static checks, canonical content and checkpoint links. It does not edit or execute source. The existing work-suggest static validator now shares the expanded reference adaptation routine; its validator version is bumped to static-v2 so old assessments are not silently reused. Existing historical results are preserved. A target must be an actual unfinished return placeholder, not a partial expression or comment. Candidate review becomes stale after the indexed reference changes, as before.

## Measured comparison with v0.14

| Identical evaluation group | v0.14 neural route | v0.15 explicit reference reuse + unchanged plain neural route |
|---|---:|---:|
| Unassisted elementary coding | 33/38 | 33/38 |
| Reference-guided coding | 41/48 | 48/48 |
| Earlier fresh reference tasks | 96/128 | 128/128 |
| Composition tasks | 46/128 | 128/128 |
| Fixed combined suite | 216/342 | 337/342 |
| Separate new structures (not part of release metric) | 0/64 | 64/64 |

**Overall measured benchmark improvement: +56.02% relative**, from 216/342 (63.16%) to 337/342 (98.54%), or +35.38 percentage points. This is a system-level comparison of explicitly reference-conditioned code adaptation plus the same plain neural completions. The reference supplies the required expression structure, so exact AST agreement does not measure novel code synthesis, general intelligence, runtime correctness, or a stronger neural network. The separate 64 cases exercise eight additional expression templates and were authored for this refinement.

On 304 paired requests, median of five warm sequential runs: v0.14-style neural generation 1.876669 seconds; static transfer 0.037110 seconds; **50.57x** faster for this narrow operation. Models were already loaded for the comparison; topic lookup, startup, laptop-specific power consumption and general inference are not measured. Full case-level results and timings: `refinement-v15.json`. Reproduce with `python refinement15_benchmark.py` in the source folder with compatible PyTorch.

## Installation and new commands

```bash
unzip Seth-Native-v0.15.zip
cd seth-native-v15
bash install.sh
seth-native15 info
seth-native15 adaptive resolve $'def measure(a,b): return len(a)+len(b)\ndef measure(x,y):\n    return '
seth-native15 adaptive resolve-topic Math $'def measure(x,y):\n    return '
seth-native15 work-resolve 1 --reference-path ref.py
```

Topic and workbench commands assume a previously indexed topic and appropriate current work item; replace illustrative names and IDs with actual ones. Installation creates version-isolated app and training directories, seeded from the packaged model weights. Existing v0.14 installation and shared waypoint DB remain accessible. Locally retrained v0.14 weights are not automatically imported. Use `SETH_USE_SYSTEM_PYTHON=1` if compatible PyTorch is already installed. The isolated v0.14 → v0.15 system-Python installation preserved existing notes and checkpoints, verified database integrity, exercised the new commands, and confirmed both installed selected weights match v0.14. Network installation and the actual ThinkPad were not tested.

## Verification

**235/235 automated tests passed** (215 inherited, 20 new). New tests cover simultaneous renaming, nested operations, method chains, slices, conditionals, name collisions, unsupported bindings, context-independent reference transfer, output bounds, strict placeholders, no neural-runtime import, project/topic scope, stale and ambiguous references, archived candidate deduplication, static comparison, and non-execution. `tests-v15.log`, `tests-transfer-v15.log`, `installer-v15.log` are included. The test suite still emits some inherited SQLite ResourceWarnings; passing tests do not establish that all resources are leak-free. No multi-day or live laptop benchmark, neural training, arbitrary repository repair, or autonomous self-modification was performed.

The following prior-release documentation is retained for historical reference; the progression and vision tables at its end have been updated for v0.16.

---

## Historical v0.14 — Compositional Intelligence

Seth now has two original neural checkpoints: the unchanged general coding model (10,100 updates) and a composition specialist descended from it. The specialist was trained for 1,500 additional updates; the selected checkpoint is at 11,450 and the resumable latest checkpoint at 11,600. Both have 266,400 trainable parameters and a 192-byte context. No pretrained weights, Qwen, Ollama, or external AI provider. PyTorch is the numerical runtime. An explicit deterministic router selects a checkpoint for narrow reference-conditioned Python expression tasks, preserving the original model for other prompts. The existing general completion commands and knowledge database are unchanged.

## v0.14 measured results

| Benchmark (exact AST expression matches) | v0.13 | v0.14 adaptive |
|---|---:|---:|
| Unassisted elementary code | 33/38 | 33/38 |
| Original reference-guided code | 41/48 | 41/48 |
| Earlier 128-example reference benchmark | 96/128 | 96/128 |
| New held-out composition benchmark | 0/128 | 46/128 |
| Combined suite | 170/342 | 216/342 |

Combined accuracy: 49.71% → 63.16%, a 13.45 percentage-point increase, or **27.06% relative improvement in correct answers**. This is the release-to-release comparison metric, not a general intelligence percentage. The new suite uses 16 expression templates (nested operations, ordered operands, constants, chained methods, conditions) with independently seeded identifiers. The 128 audit prompts were not used in training or checkpoint selection; the older 38/48 cases were used for checkpoint selection, and the earlier 128 reference cases are not new to the project. The audit uses the same expression families as the training curriculum, not unseen problem types. Exact AST matches are not execution or proof of semantic correctness. The adaptive benchmark uses 48 output bytes and the same routing rule as the CLI. The specialist alone regressed on old cases, so it is deliberately not a replacement for the general checkpoint. The best specialist was chosen by summed selection-set accuracy at step 11,450 (22/38, 27/48, 59/128 selection examples). The last 150 updates remain in latest.pt for training continuation. The current general checkpoint is byte-identical to v0.13. Files: `intelligence-v14.json`, `seed/composition-metrics.jsonl`, `tests-v14.log`, `installer-v14.log`.

### New commands

```bash
seth-native14 adaptive complete $'def audit_tl(qc, pee): return len(qc) + len(pee)\ndef audit_tl(lwy, vix):\n    return '
seth-native14 adaptive topic Math $'def f(x, y, z):\n    return '
seth-native14 adaptive benchmark --output benchmark-v14.json
seth-native14 composition-train --resume --steps 300 --every 150
```

The topic example assumes an existing Math topic with a unique current indexed reference for f. Results identify the chosen checkpoint hash and step, and the topic variant includes the exact reference revision. It loads only the chosen neural model for an individual completion. The two checkpoints consume more disk space; no laptop energy or speed improvement is claimed. A long-lived API object may retain both models. The new `composition-train` command is user-initiated; resume uses batch 16 and the matching corpus fingerprint, and updates the specialist selection checkpoint based on its fixed selection suite. Original `train` still trains the general model in its separate directory. Older installations are retained. Existing workbench, self-audit and general-completion commands still use their previous general-model path; the adaptive mode is opt-in. No automatic editing or arbitrary code execution. A sample installer run produced the wrong identifier even though the returned expression parsed; it remained labeled unverified.

**Verification:** 215/215 tests passed, including 205 inherited and 10 new tests. An isolated v0.13-to-v0.14 installation with system PyTorch preserved an existing knowledge record and checkpoint, passed integrity verification, ran adaptive completion, and resumed training to step 11,601 in a temporary home. Actual laptop installation and multi-day endurance are not tested. New training source, weights, and evaluation data are included. Neural context is finite; the Waypoint Wiki remains external memory.

## Mission: Seth as an independent, growing system

Seth is intended to be a persistent local intelligence that accumulates experience, learns to use software and authorized devices, adapts to its available computation, and improves through measured experiments. Its native neural model, tools, durable knowledge and hardware runtime are separate components. The long-term design does not assume that a single model can accomplish everything. Control of resources is intended to be explicitly delegated, observable and revocable; experimental self-development must be isolated, tested and reversible.

## Install

Extract the ZIP and enter `seth-native-v14`, then `bash install.sh`. Python 3, venv and CPU PyTorch are needed. Set `SETH_USE_SYSTEM_PYTHON=1` to use an already installed compatible PyTorch. An isolated v0.13-to-v0.14 system-Python installation preserved the earlier checkpoint and command and passed integrity verification. Network installation and the target ThinkPad were not tested. v0.14 has separate general and specialist development directories, seeded with the packaged checkpoints; locally trained earlier weights are not automatically imported. It shares the existing source index, manual notes and task ledger. The Atlas reads an existing initialized waypoint database; it does not create databases, execute source, scan source directories, migrate tables or write knowledge. Back up your state directory before upgrades, especially before copying a live SQLite database; stop writers and use SQLite backup tooling or copy the entire closed database state.

## Architecture

A topic is a virtual folder of links, not a directory that contains copied files. All source revisions, topic notes, and checkpoint manifests share one SQLite `blobs` table keyed by SHA-256. The original working files are not moved or deleted. The older full-text source search index retains derived text chunks, and SQLite/WAL, backups and model training checkpoints require separate storage. One canonical archived body per unique byte sequence is not a claim of exactly one physical copy across the disk.

- Registered roots dynamically expose their current indexed revisions. A topic may register multiple roots.
- Explicit pinned revision links can point to an exact source revision from another topic, including historical and deleted sources.
- Knowledge records (finding, procedure, failure, test, note, design) link to canonical bodies and evidence revisions. Linking a record into another topic reuses its ID and body. Evidence links can accumulate on a knowledge record; the checkpoint manifest retains the evidence set as it was at capture time.
- Directed related-topic links permit navigation between topics and can form cycles. They do not silently include all related-topic contents in retrieval. Sharing a specific file or record requires an explicit link. This is organizational scope, not separate-user security; this is a single-user local database.
- Checkpoints capture the topic's file revision IDs, knowledge record IDs, evidence IDs, related-topic IDs, summary, next action, and preceding checkpoint ID. Repeating the latest identical checkpoint does not create another. Changed source does not rewrite previous snapshots. Manual checkpoints remain supported. The workflow commands below also create checkpoints automatically when an observed source snapshot changes.

## Create a topic and use the wiki

```bash
seth-native14 topic-new '!Scale'
seth-native14 topic-add-root '!Scale' /path/to/your/Scale/repository
seth-native14 topic-new Animation
seth-native14 topic-link '!Scale' Animation
seth-native14 topic-search '!Scale' witnessPose
seth-native14 topic-show '!Scale'
seth-native14 wiki
```

Open the printed local URL in the browser while the wiki command runs. It binds only to 127.0.0.1, uses a random per-session URL token, escapes all source text, has no write interface and includes restrictive browser headers. No network account or external server is needed. Keep the URL private. This browser is intended for a single local user, not remote or multi-user hosting. Topics are displayed as linked pages rather than physical filesystem folders. Stop the wiki with Ctrl-C.

`topic-add-root` indexes supported text files. `topic-refresh NAME` updates all registered roots and reports errors. Source limits: supported text extensions (now including Kotlin, Gradle, XML, CMake and PowerShell, and certain build filenames), max 256 KiB per file, skips hidden/build/symlink paths and invalid UTF-8. Oversized/unreadable files are invalidated in the current index, while historical revision bodies remain accessible. Status means current *in the index*, not necessarily current on disk. Topic search scans linked bodies lexically, returns excerpts, and is not optimized for millions of files. It never executes source. Avoid registering sensitive directories or secrets. The index preserves historical data until manually managed; deleting an original file does not erase its indexed history.

## Sharing and checkpoints

```bash
seth-native14 topic-pin Animation 17
seth-native14 topic-note '!Scale' finding 'Pose discovery' 'See the indexed pose code.' --revision 17
seth-native14 topic-link-note Animation 1
seth-native14 topic-save '!Scale' 'Located pose code' 'Inspect the callers'
seth-native14 topic-checkpoint 1
seth-native14 topic-read 1
seth-native14 revision 17
seth-native14 topic-stats
seth-native14 topic-verify
```

Numbers above are illustrative. Use IDs returned from your own database. Refresh before checkpointing when you need the latest source. Verification checks SQLite integrity, foreign keys, canonical body hashes and checkpoint file/knowledge references. It is not a guarantee against every possible corruption or a backup.

## Native model access

```bash
seth-native14 complete-topic Animation $'def add(x, y):\n    return '
seth-native14 info
seth-native14 benchmark
seth-native14 train --resume --steps 1000 --every 250
```

`complete-topic` selects a simple Python single-return function with the exact same name and positional arity from current, explicitly linked indexed files. It deduplicates identical source bodies, declines ambiguous references, ignores historical source for automatic completion, and checks the prompt/output byte budget. Use `--path` to select a unique reference. It feeds the selected example into the original neural model, not a different model. This is not general natural-language reasoning, autonomous editing or a Rust/C++ coding agent. Source and knowledge retrieval support other text languages, but automatic neural completion remains limited to simple Python functions. No generated code is executed. External storage can continue to grow; the model context is still finite. Train only on explicit curated data, not automatically on retrieved source or model outputs. The v0.10 resume path uses the packaged balanced curriculum and resumable 10,100-step checkpoint. It updates latest.pt and up to four recovery snapshots, but deliberately does not overwrite best.pt (the deployed model); experimental weights require explicit review and selection. Resume verifies corpus fingerprint and batch size.

## New in v0.5: project workflows

A workflow is a durable, **read-only** observation of one explicitly registered project root and a human-supplied goal. It does not interpret the goal as a command, generate patches, run tests, execute project files or train the neural model. It automatically records:

- A baseline and changes in indexed source revisions, including newly added and removed paths, and files which cannot currently be indexed.
- Language/file counts, recognized build entry points, Python parsing errors, possible merge conflict markers, and lexical source matches for the goal (revision and line references, not duplicate source bodies).
- An evidence-linked knowledge report, topic checkpoint, and linked workflow event. The index updates, report, manifest and checkpoint commit in one SQLite transaction; an exception before commit rolls everything back.
- Unchanged snapshots create no additional events. Reverting source to an earlier body creates a new revision pointing to the original canonical SHA-256 body.

Example (replace the path with the actual project path; IDs are examples):

```bash
seth-native14 workflow-new '!Scale' '/path/to/Scale' 'Investigate witnessPose animation'
seth-native14 workflow-list
seth-native14 workflow-show 1
seth-native14 workflow-step 1
seth-native14 workflow-watch 1 --interval 30
```

`workflow-new` creates or reuses the same topic/root/goal and takes the first observation. `workflow-step` takes one observation. `workflow-watch` polls in the foreground until interrupted; optionally add `--cycles 10` for a bounded run. Stop using Ctrl-C and restart with the same ID. It does not autostart on boot, and it does not promise uninterrupted operation across power loss. The watcher and read-only wiki no longer import PyTorch. The wiki shows workflow history under its topic, with links to exact checkpoints and archived revisions. It does not indicate whether a watcher is actively running.

A watcher checks snapshots, not every filesystem event: intermediate edits between polls can be missed, and concurrent external editing can produce a mixed-time snapshot. It reads and hashes supported files each cycle; use longer intervals for big projects. The knowledge DB must live outside the observed project. It skips hidden files and symlinks, rejects a changed root symlink, and reports unavailable supported text files. It cannot guarantee that a project contains no confidential data. Only register directories you intend to archive. Automatic reports and checkpoint manifests retain references to prior revisions; storage still grows with source changes, metadata, indexes, and checkpoint history. There is no automatic pruning. The observer's checks are limited to the supported text formats, basic Python AST parsing and heuristic marker detection; it is not a compiler, Android emulator diagnostic or full static analyzer. Goal matching is lexical, not neural reasoning. Existing v0.4 topics and historical checkpoints remain in the same DB; new tables are additive. Neural weights are unchanged, with a 192-byte context and 9,500 training updates. v0.5's new model directory starts from the packaged weights rather than automatically copying any later personal training in v0.4.

### v0.5 validation

- 57/57 automated tests passed (40 previous, 17 new workflow tests), including transaction rollback on interruption, historical retention, unavailable-source invalidation, migration, deduplication, scope, static-only diagnostics, lexical retrieval, and wiki links. Run `python3 -m unittest -v test_workflow test_topics test_topic_ground test_upgrade test_grounded test_tasks` from the extracted source directory. See `tests-v05.log`.
- Actual !Scale source archive: 62 indexed files, three goal-related references, three observations (initial, temporary edit, restoration), no duplicate checkpoint for an unchanged scan, original content hash reused after restoration. The archive was extracted to a temporary directory; its original contents were not modified. See `workflow-real-source-test.json`.
- Installed CLI watch/stop/restart smoke test and unchanged native model check are documented in `installer-v05.log`. Multi-day endurance and the target ThinkPad remain untested.

## Previous release tests and results (v0.4)

- 40/40 automated tests: 24 previous tests plus 13 topic/wiki tests and 3 topic-completion tests. Run `python3 -m unittest -v test_topics test_topic_ground test_upgrade test_grounded test_tasks` from the extracted directory with PyTorch. See `tests-v04.log`.
- A real cross-topic neural benchmark (`python3 topic_benchmark.py`) produced 37/48 correct expression AST matches, with 48/48 reference selections. All 48 reference bodies were shared with a second topic without additional canonical bodies. These are the same synthetic benchmark templates consulted in v0.3; not a new blind benchmark. We did not execute generated code. See `topic-benchmark.json`.
- Actual !Scale archive test: 61 indexed files, 3 topics, the same witnessPose revision linked across all three, one knowledge record linked from all three, and one immutable topic checkpoint. 62 unique canonical bodies including note/checkpoint (some source contents were identical); hash and database integrity checks passed. See `topic-real-source-test.json`. The test used a temporary database and did not bundle the user's source files or import the demo into their installed instance.
- Existing trained weights are unchanged. No further training iterations in v0.4. v0.3 benchmark results remain included for comparison, with no claim of new intelligence improvement from training.
- No PenguDroid repair, autonomous coding, self-modification, multi-day endurance test or general conversation capability.


## New in v0.6: hardware discovery and measured runtime optimization

```bash
seth-native14 hardware
seth-native14 runtime-tune --record-topic 'Seth Runtime'
seth-native14 runtime-show
```

`hardware` inventories the visible CPU model, logical CPUs, CPU affinity, root cgroup v2 CPU and memory limits, available memory, free disk space, visible DRM graphics devices, and battery/AC state if exposed by Linux. It does not change operating-system settings, power controls, or devices, and does not measure GPU capability or battery energy. Nested cgroup limits may not be reflected. No PyTorch import is needed for inventory. Training defaults to at most four threads within the detected CPU budget, with an explicit override available. CPU-only inference remains the supported backend.

`runtime-tune` measures baseline and cached greedy inference at several thread counts (up to eight, within the detected CPU budget). It compares generated strings with a baseline, rejects discrepancies, then records the lowest median elapsed time among candidates with matching results. The four sample prompts include a near-context-limit example. Each candidate is warmed up before timing; default three repetitions. It is a small microbenchmark, not a universal workload optimizer or power benchmark. Timing can vary with background load and thermal conditions. It does not change system CPU affinity or launch arbitrary code. The cached decoder reuses attention keys and values across generated bytes, rebuilding the entire sliding window when absolute learned positional embeddings need to reset. Sampled generation uses the original decoder. Floating point differences are possible outside tested prompts.

The local runtime profile is bound to the model file SHA-256, CPU/affinity/visible cgroup signature, PyTorch version and runtime version. A changed model, changed hardware allocation, or malformed profile returns to the conservative baseline. Greedy completion, project completion and topic completion all consume this profile after explicit tuning. Retuning is user-initiated. The shipped profile report is evidence from the development environment, not a preselected configuration for the ThinkPad.

With `--record-topic`, the actual measurement results are archived as a canonical test record, linked to a named topic and captured in its checkpoint. Another topic can link the same record. The JSON runtime configuration is also retained separately for fast local loading. No model-generated code is run. All prior waypoint and workflow features remain available.

### v0.6 verification

- 68/68 automated tests passed, including all 57 v0.5 tests and 11 new runtime/knowledge tests (`tests-v06.log`).
- Both paths produced identical raw outputs for 86/86 previously used benchmark prompts. The same 25/38 unassisted and 37/48 reference-guided expression matches were retained. This is regression testing, not a novel generalization benchmark. The single-pass runtime for those 86 prompts was about 0.968 s baseline vs 0.494 s cached (roughly 49% less time, 1.96x throughput), on the development CPU with two threads. See `runtime-regression-v06.json`.
- The four-prompt tuner measured 1, 2 and 4 threads, both backends, three repetitions. Two-thread cached inference won with 0.0272 s median vs 0.0362 s for two-thread baseline. All six configurations matched the four reference strings. See `runtime-benchmark-v06.json`.
- An isolated installation using existing CPU PyTorch passed: installed CLI inventory, tuner, topic recording, completion, and database integrity verification (`installer-v06.log`). Network dependency installation and the target laptop were not tested.
- The model checkpoint is byte-identical to v0.5. Neural parameters (266,400), cumulative training (9,500 steps), context (192 bytes) and coding accuracy did not increase. No claim is made about power savings, laptop speed, long-duration reliability, or GPU inference.

## New in v0.7: persistent development workbench

The project observer automatically creates work items from static diagnostics and goal-related source matches. Each item is tied to the precise indexed source revision and originating observation. Repeated scans of unchanged source do not duplicate items. Earlier items remain browseable after source edits/deletion; their evidence becomes historical. A changed source revision creates a new item if the issue or goal match is found again. A historical item is not proof that an issue was fixed. Goal matches are suggestions to inspect, not diagnosed defects. Work items are deterministic, not an independently generated neural plan. The index is a snapshot, so current means current **in the index**, not a guarantee of live disk state. The planner, static checks, and review history do not load PyTorch.

```bash
seth-native14 workflow-new '!Scale' /path/to/Scale 'Investigate witnessPose animation'
seth-native14 work-list 1 --current
seth-native14 work-show 1
seth-native14 work-plan 1
```

`work-plan` backfills items from an existing workflow's latest recorded observation, including v0.6 workflows. `work-list` puts current outstanding items ahead of reviewed/dismissed and historical items. IDs in examples are illustrative; use the actual workflow, item, and candidate IDs returned by the CLI. Work items are accessible from the project's local wiki page. Source scans and item planning commit in one SQLite transaction.

### Compare and evaluate candidate changes without touching project files

```bash
seth-native14 work-check 1 /path/to/revised-file.py
seth-native14 work-candidate 1 --diff --body
seth-native14 work-review 1 ready_for_external_test 'Review behavior separately' --candidate 1
```

`work-check` accepts an explicitly provided UTF-8 text candidate (maximum 256 KiB), archives the text by content hash, and compares static checks before and after. It checks Python compilation (creating a code object, never executing it), Python's JSON parser for JSON files, and possible merge markers. Other languages have no syntax validator and receive `partial_static_only` unless a check fails. Python/JSON success is not a build or behavioral test; v0.8 adds a separate bounded case evaluator described below. `static_failed` includes failed reference comparison for supported neural/symbolic candidates; `unchanged` indicates identical body text. Results include exact base and candidate SHA-256 values, canonical content, comparison, provenance, and an immutable topic checkpoint. Duplicate candidate evaluations for the same item and provenance reuse their existing record. Diffs are for inspection, not an automated patch mechanism. Both failed and successful candidates are retained. The original repository is never edited, built, imported, or executed by this workbench. The bounded evaluator interprets only a restricted, pure expression AST.

`work-review` records user-supplied decisions (`reviewed`, `needs_changes`, `ready_for_external_test`, `dismissed`, `needs_review`) and notes as linked knowledge. It keeps review history; it does not execute tests, apply patches, or claim behavioral verification. Ready-for-external-test requires a specified candidate whose available checks passed, and stale reference evidence reopens review. A later source change retains older candidates and reviews, but prevents new reviews against obsolete base revisions. Work items are reviewed in the CLI; the wiki is read-only.

### First native-to-workbench integration

```bash
seth-native14 work-suggest 1 --reference-path reference.py
```

`work-suggest` explicitly invokes the original native model for a narrowly supported task: a file containing one simple Python function with an unfinished final `return` expression, plus a uniquely selected current topic-linked function with the same name and arity. The selected reference, base revision, and model checkpoint hash are recorded. If reference plus output exceeds the 192-byte context or no unique reference exists, it does not invent a candidate. No general agent planning or multi-file editing is implemented.

For a subset of expressions using only parameters, supported literals, operators, comparisons and conditional expressions, the evaluator compares the generated expression's AST against the reference after parameter renaming. Calls, attributes, external names and unsupported constructs are not accepted by this symbolic method. A mismatch is archived as a failed candidate even if syntax is valid. Where supported, a separate candidate is produced by deterministic AST parameter substitution and explicitly labeled `symbolic_reference`, not attributed to neural learning. Matching a reference is a structural check, not proof the reference itself is correct, not independent semantic validation, and not a runtime test.

### v0.7 verification

- 92/92 automated tests passed (68 inherited tests, 24 new workbench tests). Run `python3 -m unittest discover -v` in the extracted source directory. See `tests-v07.log`. Covered automatic planning, migration/backfill, deduplication, source and reference staleness, interrupted transactions, scope, size limits, review history, native integration, symbolic checks, and escaped wiki pages.
- Actual !Scale source archive: 62 files indexed; three goal-review work items for `game-expedition.cpp`, `witness-crawl-smoke.cpp` and `game.hpp`; zero duplicate work items on a second unchanged observation; database integrity passed. No game code was edited or executed. See `workbench-real-source-test.json`.
- Native demonstration: for `def add(x, y): return ...` with the selected reference `def add(a, b): return a + b`, the actual neural output was `b`. It compiled but failed reference AST comparison. A separately attributed symbolic candidate produced `x + y` and passed the structural check. Both candidates remain archived and the original was unchanged. See `workbench-native-demo.json`. This is a single demonstration, not a new intelligence benchmark.
- Packaged `seed/best.pt` and `seed/latest.pt` remain byte-identical to v0.6. No additional training was performed. Existing CPU runtime optimization and profile reuse remain available (the profile is still named `runtime-profile-v06.json` because the inference runtime has not changed). The native model's weakness is explicit; this release improves the workflow and evaluation rather than the model's general reasoning.
- Isolated system-Python installation, migration from v0.6, and installed CLI smoke tests are recorded in `installer-v07.log`. Target hardware, multi-day execution, and network dependency installation remain untested.

## v0.8 — Reproducible behavioral evidence

The earlier static checker can distinguish a syntactically valid candidate from an invalid one, but cannot show whether a valid function returns the intended result. The new `behavior` subsystem checks explicit expectations against archived source and candidate text. It is independent of PyTorch.

Example test specification for a standalone `add` function (save as `cases.json`):

```json
{"function":"add","cases":[{"args":[2,0],"expected":2},{"args":[2,3],"expected":5},{"args":[-4,2],"expected":-2}]}
```

```bash
seth-native14 behavior-run 1 cases.json
seth-native14 behavior-list 1
seth-native14 behavior-show 1
seth-native14 behavior-replay 1 2
seth-native14 behavior-compare 1 2
```

IDs are illustrative, not necessarily present on your installation. `behavior-run` takes a candidate ID; `behavior-list` takes a candidate ID; `behavior-show` takes a run ID; `behavior-replay` takes an archived run ID and a new candidate ID; `behavior-compare` takes two to 32 distinct run IDs. Compare requires the same exact work item, base revision, suite and evaluator version. Ranking prioritizes supported results without observed regressions, then count of passed cases. It is not a promotion or deployment action. Replay permits later revisions of the same source path in the same workflow, using the same canonical suite body. A stale base or reference prevents new case runs, but previous results remain readable. The index's freshness is not proof of live disk state.

The evaluator supports exactly one standalone Python function with at most 16 unannotated positional parameters and a single return expression. It supports signed 64-bit integers, booleans, arithmetic (+, -, *, //, %), comparisons, logical operators, and conditional expressions; all intermediate numeric results must fit the signed 64-bit bound. It supports up to 128 explicit cases and 256 AST nodes; suite files are capped at 64 KiB and candidate source is capped at 256 KiB. It rejects calls, imports, attributes, decorators, external names, loops, exponentiation, and unsupported signatures or data types. No Python source is executed with exec/eval or a subprocess. It is an interpreter for a small expression language and not a general Python execution sandbox or repository test runner. Results must match both the expected value and type. Overflow, division by zero and unsupported expressions are recorded rather than ignored. Exact duplicate case inputs with the same expectations are deduplicated; contradictory expectations are rejected.

Test specifications and results are stored as canonical hashed bodies. Each run links to its candidate, base source revision, reference evidence, and a new topic checkpoint. Failed and unsupported runs are preserved. The same candidate, suite and evaluator version reuse the previous run. The local wiki lists results on candidate pages. Case success means only that the specified cases passed, not that a whole project works, that a reference is correct, or that a generated candidate is safe or ready to deploy. An unsupported original is reported separately, not counted as failing all cases. This subsystem does not apply any changes to the original repository, learn new neural weights, or autonomously select tests.

### v0.8 verification

- 121/121 automated tests passed: 92 inherited and 29 new. See `tests-v08.log` and `test_behavior.py`.
- Installed CLI demonstration migrated a v0.7 workflow, archived an explicitly supplied corrected arithmetic candidate, and compared three expected cases. Original: 1/3, candidate: 3/3, two improvements, zero regressions. Replaying the same suite reused the existing run. Database integrity passed. See `behavior-installed-demo.json` and `installer-v08.log`.
- Native model demonstration: the model's candidate used an unsupported external variable, while the separately attributed symbolic candidate passed 3/3 explicit tests. The unfinished original could not be evaluated. Both results were archived, and the original file remained unchanged. See `behavior-native-demo.json`. This is a narrow example, not a general coding benchmark.
- The regression test detects a candidate losing previously passing cases. Tests also cover stale source/reference evidence, cross-project replay rejection, comparable versus incomparable runs, atomic rollback after interruption, identical canonical suite reuse, exact value types, arithmetic bounds, and a 128-case workload.
- Original neural checkpoints are byte-identical to v0.7 (266,400 parameters, 9,500 cumulative training updates, 192-byte context); no new training or performance measurements. The earlier runtime optimization remains in place. A real laptop run, network dependency installation, and multi-day endurance have not been verified.

## v0.9 — Refinement of the existing foundation

This is an engineering refinement release, not a new neural training phase. It retains the native 266,400-parameter network, 192-byte context and 9,500-step checkpoint. Both seed weight files are byte-identical to v0.8.

- **Reusable static diagnostics.** Results are indexed by canonical source digest, parser language and diagnostic-engine/Python version. Identical source content can share an analysis, but each finding still carries its own current path and exact revision. A failed observation transaction also rolls back its cache writes. The underlying source scan still reads and hashes files to detect edits; caching accelerates the diagnostic phase rather than eliminating scanning.
- **Improved source retrieval.** Full-text search ranks the best matching chunk from each file before returning additional chunks from that file. Adjacent query words can also match a joined identifier, such as `witness pose` finding `witnessPose`. Goal-based workflow retrieval uses the same ranking. The Wiki's lexical scorer gives exact identifier/word matches more weight than incidental substrings and reuses a canonical body's score within a query. These are lexical heuristics, not semantic embeddings; broad queries still may match unrelated code. Topic search still scans explicitly linked bodies and has not been benchmarked at massive scale.
- **Checkpoint verification.** The integrity checker validates parent ordering and topic ownership, snapshot reference types and uniqueness, evidence associations, related topics and current revision-to-path consistency, in addition to original hash and SQLite checks. It is not a cryptographic authenticity mechanism or a full disaster-recovery test.
- **Behavioral evaluator.** The signed 64-bit minimum literal is handled correctly, overflow remains rejected, and Python keywords are rejected as function names. Evaluation reports use a new engine ID (`pure-int-v2`); comparisons cannot silently mix old and new engine reports. Earlier results remain available as history.
- **Reliability.** Several legacy SQLite paths now explicitly close connections. Grounded-completion defaults point to this release's installed model instead of a prior version. The full inherited test suite passes.

### v0.9 measured verification

- **142/142 tests passed**: all 121 inherited tests plus 21 refinement tests. See `tests-v09.log` and `test_refinement.py`.
- Real !Scale source fixture: 62 indexed files, 1 cache hit and 61 misses on first observation, 61 hits and 1 miss after one edit, 62 hits and 0 misses after restoring the original content. Three historical workflow checkpoints and successful integrity verification.
- On nine paired diagnostic-only measurements using that archive, the median was 4.903 ms with an empty cache and 0.802 ms with a populated cache. This is a 6.11x measured diagnostic-phase speedup, not an end-to-end speedup or a power measurement. See `refinement_benchmark.py` and `refinement-real-source-v09.json`.
- Installed CLI migration: v0.8 created a workflow, v0.9 resumed it after a source change, and verification succeeded. The earlier v0.8 command remained operational. See `installer-v09.log`. System-Python installation only; network dependency installation and target ThinkPad remain untested.

## v0.10 — Balanced acceleration

- **Strength:** 600 additional updates on existing synthetic unassisted and reference-conditioned examples. Completion targets are masked so the vocabulary projection is evaluated only at scored positions. The packaged checkpoint has optimizer and RNG state and a curriculum fingerprint, and can resume without overwriting the deployed model. A separate training run initially reached 42/48 reference examples; the reproducible resumable run selected for packaging reaches 41/48. The plain score is 33/38 for both. Selection used the previous 86-task benchmark; a separate fresh 128-case reference test reached 96/128, compared with 61/128 for v0.9. These are exact AST matches, not general software engineering or functional execution tests. No benchmark examples were added to training.
- **Speed:** Persistent Python reference catalogs key derived function entries by canonical digest and parser version. A lookup only returns currently authorized/indexed revision references; ambiguity handling and topic deduplication are unchanged. In a 48-file synthetic fixture, median repeated lookup fell from 21.177 ms to 0.930 ms (22.8x), with the in-memory cache cleared before each repeat. The first catalog build took 74.098 ms compared with the previous 22.632 ms initial lookup. The cache pays off over repeated work; it consumes additional derived index storage. Cache writes are transactional and a parser-version change invalidates previous analysis. Source scans also preload current digests in one SQL query instead of one query per unchanged file; all files are still read and hashed.
- **Training efficiency:** The measured batch had 338 scored positions out of 2,568, avoiding about 87% of vocabulary-projection positions. Forward/backward median changed from 40.999 ms to 38.402 ms (about 6.3% faster by elapsed-time reduction). The loss and gradients were checked against the full projection. This is not an equivalent reduction in entire model compute or measured energy use.
- **Inference:** Experimental preallocated KV and full-prefix batching were not faster on this fixture, so the v0.9 cached decoder and baseline generation were retained. All 86 outputs match across versions using the same new weights. Timing differences were small and did not demonstrate an inference speedup. The hardware profile is versioned separately.
- **Verification:** 156 automated tests, including new training-resume, gradient-equivalence, persistent catalog, version invalidation, atomic rollback and source-change tests. Isolated system-Python v0.9-to-v0.10 installation preserved the existing workflow and database. The installed benchmark returned 33/38 and 41/48; one additional training update left deployed weights at 10,100 steps. See tests-v10.log, installer-v10.log, strength-final-v10.json, strength-fresh-v10.json, persistent-reference-v10.json, efficiency-v10.json and speed-v10.json. Actual ThinkPad performance, battery consumption, network install and multi-day endurance remain untested.

## v0.11 — Efficient throughput

This release changes software execution and storage algorithms, not neural intelligence. The packaged `seed/best.pt` and `seed/latest.pt` are byte-identical to v0.10 (SHA-256 `f9751dab3102ca55c9830baffdb447ebd464656efbedb3dd7ce5df37bebb8148`).

### Parallel greedy completions

`complete-batch` accepts a local JSON file containing independent prompts and output-byte budgets. Example `requests.json`:

```json
[{"prompt":"def add(x,y):\n    return ","tokens":48},{"prompt":"def multiply(x,y):\n    return ","tokens":48}]
```

```bash
seth-native14 complete-batch requests.json --batch-size 16
```

The decoder groups prompts by initial window length, right-pads within a batch and gathers the final valid token before projecting to vocabulary. Causal attention prevents valid positions from seeing padding. Finished requests are removed from subsequent iterations; each result keeps its original order and budget. Context rollover retains the original position-reset semantics. It retains only the bounded model context for each request. Maximum 32 requests per batch, 2,048 requests per file, 512 generated bytes per request, 64 KiB per prompt and a 4 MiB JSON file. Batch size is configurable, not automatically selected; 16 was selected as a reasonable default on this small model and development fixture. The existing single-request decoding paths and hardware profile remain unchanged. Greedy only; no sampling, training, file editing or generated-code execution. Floating-point differences outside the tested workloads remain possible.

Five rotated-order timing repetitions at two CPU threads, same v0.10 model weights:

| Workload | Sequential baseline | Sequential cached | Batch 16 | Raw output agreement |
|---|---:|---:|---:|---:|
| Prior 86 prompts | 910.20 ms | 472.21 ms | 403.31 ms | 86/86 |
| Additional 128 prompts | 1288.76 ms | 612.72 ms | 556.58 ms | 128/128 |

All tested batch sizes (4, 8, 16, 32) matched the baseline on all 214 prompts. Batch 16 delivered approximately 1.17x and 1.10x throughput over cached sequential generation and 2.26x and 2.32x over the unoptimized sequential baseline. Batch 32 was marginally faster on the 86-prompt workload but slower on the 128-prompt workload. This is throughput for many independent requests, not a single-response latency or accuracy improvement. The additional examples are for output equivalence testing, not a new intelligence score.

### Source and knowledge efficiency

- Initial indexing and changed-file replacement use a narrow FTS path query followed by exact root/path checks, with exhaustive fallback for non-ASCII paths. Unchanged source files still undergo full byte hashing; only decoding and chunk construction are skipped when identical. Full scan and history semantics are retained.
- Warm project reference selection uses a composite SQLite index and set-based queries, returning at most two possible references to distinguish a unique match from ambiguity. Only missing canonical bodies are parsed. Topic-scoped reference selection groups digest queries in bounded sets and preserves per-path provenance. The new index is additive and does not change stored source contents. First catalog construction incurs index maintenance overhead.
- Topic member discovery uses a union of explicitly linked revisions and current registered roots. Checkpoint evidence is fetched in one query instead of one query per record. Topic lexical search skips repeated chunk scoring for canonical bodies with no matching terms, preserving title-only results, Unicode case folding, and ranking. Retrieval remains lexical, not semantic.
- `ground` and topic-reference utilities can be imported without loading PyTorch. This avoids neural runtime overhead for source-only operations, but neural completion still needs PyTorch.

| Measurement (development environment) | v0.10 | v0.11 |
|---|---:|---:|
| Initial index, 600 files | 536.16 ms | 269.23 ms |
| Unchanged 600-file scan (median 9) | 20.88 ms | 20.74 ms |
| One-edit scan (median 9) | 24.78 ms | 23.61 ms |
| Initial reference catalog, ~48,000 functions | 1297.02 ms | 1383.35 ms |
| Warm reference lookup (median 15) | 5.06 ms | 2.64 ms |
| Absent-term topic query (median 7) | 73.32 ms | 10.87 ms |
| !Scale witness-pose topic query (median 9) | 94.15 ms | 71.63 ms |
| Peak RSS of complete storage benchmark process | 266,468 KiB | 106,884 KiB |

The large fixture is synthetic; the !Scale fixture is the supplied archive. The real query returned the same 12 ranked source matches, and both fixture databases passed integrity checks. Repeated reference results retained identical provenance. Initial-index and cold-catalog measurements are single runs per version; other timings are medians as specified. The v0.11 cold catalog took about 6.7% longer, while repeated lookup was 1.92x faster. Peak RSS is per benchmark process, including Python, SQLite, parsed source, and the older version's PyTorch import; it is not a direct laptop RAM or energy measurement. Timing varies with hardware and system load.

Verification: 166/166 tests passed, including 10 new tests covering batch output agreement and context rollover, request bounds, lightweight imports, unusual filenames, cross-project source isolation, index rollback, reference ambiguity, topic membership, checkpoint evidence, and Unicode/title-only retrieval. `installer-v11.log` records the v0.10-to-v0.11 system-Python upgrade, preserved checkpoint, current revised reference, database integrity, batch CLI and successful older command after the upgrade. One native reference completion during migration was syntactically invalid, illustrating the unchanged model's limitations. Reproduction: `python -m unittest discover -v`; `python speed_benchmark11.py inference --output batch-speed.json`; `python speed_benchmark11.py storage --source /path/to/extracted/version --archive /path/to/Scale.zip --output storage-speed.json`. Reports: `storage-baseline-v10.json`, `storage-speed-v11.json`, `batch-speed-v11.json`, `tests-v11.log`, `installer-v11.log`. No changes to training, single-request decoding, device permissions, or power control. Actual laptop speed, energy consumption, network installation and multi-day endurance remain unverified.

## v0.12 — Evidence-led self-development

Seth can now inspect eight explicitly designated computational modules in his own installed package: native inference, cached and batched decoding, balanced training, reference retrieval, source indexing, runtime profiling, and hardware discovery. It does not import or execute the audited source, automatically modify source, run generated code, change permissions, or install changes. The audit is user-initiated. AST metrics identify review candidates (35+ physical lines or 8+ branch-like AST nodes); they are heuristic complexity cues, not correctness, vulnerability or speed measurements. Nested function branches are counted separately. The fixed module set excludes other components, so it is not a comprehensive code audit.

```bash
seth-native14 self-audit
seth-native14 self-history
seth-native14 self-compare 1 2
seth-native14 self-review 1 hardware.py 16 investigate --note 'Measure representative workloads before refactoring'
seth-native14 self-reviews 1
```

IDs and line numbers are examples; use the actual output. The audit records canonical source revisions and links them to the `Seth · Computational development` topic. Analysis is cached by content digest and parser version. Unchanged scans reuse the original audit ID without another checkpoint. Source bodies and review records share the existing canonical storage. Reviews are explicit human notes (investigate/defer/closed), not verification or deployment approval. Reviews retain their historical evidence and show whether it appears in the most recent audit of the same source root. The local wiki can display the linked reports, evidence and checkpoints. Cross-version comparisons show structural changes and availability, not whether behavior or speed improved. Cross-root comparisons do not assert that two installations are the same source lineage. Audits are snapshots, not live verification; concurrent external changes can produce mixed-time snapshots. Missing, nonregular, symlinked, unreadable or oversized files are reported as unavailable. Prior source revisions remain accessible. The audit uses the lightweight non-neural runtime.

### Demonstration: review of Seth's own computational code

The v0.11 archive had eight reviewed modules, 69 function definitions and 10 maintainability candidates. Its `hardware.inventory` function had 23 branch-like AST nodes and 22 physical lines. I (the developer, not the neural model) separated memory parsing, cgroup memory budgeting and power-source enumeration into independently testable helpers. The v0.12 `inventory` function has 9 branch-like nodes and 11 physical lines. Branching was redistributed to the helpers; the reduction in one function is not a claim that total program complexity, latency or electricity use fell. The refactor additionally tolerates malformed or negative memory values and rejects non-ASCII cgroup digit strings. Existing normal Linux behavior is retained in the tested cases. The revised audit has eight modules, 72 functions and 10 review candidates. A repeated audit reused all eight cached analyses, with no new checkpoint. Original evidence, comparison and developer review notes were preserved in a temporary database; integrity passed. See `self-review-demo-v12.json` for the actual report. The demo is not imported into the user's installation.

Verification: **184/184 automated tests passed** (166 inherited, 15 self-review tests, 3 hardware refactor tests). Coverage includes source deduplication, historical retrieval, transaction rollback, no audited source execution, symlink/nonregular-file scope, malformed source, review history and staleness, malformed memory, power-source parsing, and old-topic compatibility. `tests-v12.log` and `installer-v12.log` contain results. The neural weights are unchanged. No new training, latency, energy or autonomous coding claims. The review cycle is an initial developer-supervised maintenance system rather than a self-modifying intelligence.

## v0.13 — Evidence Atlas: connect the systems

The Atlas provides a common evidence-navigation layer above the existing Waypoint Wiki, project observer, development workbench, behavioral evaluator, self-audit and archived runtime profiles. All records remain owned by their original subsystems. No source body or report is copied into a new knowledge store. The Atlas uses a single read-only SQLite transaction per report, so the individual sections reflect one database snapshot even if another process commits during the read. It never loads PyTorch, calls the native model, executes code, edits source or makes a deployment decision.

```bash
seth-native14 atlas
seth-native14 atlas-topic '!Scale'
seth-native14 atlas-where <sha256>
seth-native14 atlas-delta <older-checkpoint-id> <newer-checkpoint-id>
seth-native14 wiki
```

An existing topic/waypoint database is required; initialize it with `topic-new` if this is a fresh installation. The CLI outputs JSON. The local Wiki has an Evidence Atlas link on its home page and each topic page. Atlas overview supports `--limit` (1–200) and `--after` (topic ID cursor). Topic reports and reverse-reference reports return up to `--limit` rows per section (default 50); totals in the overview cover the entire archive, not just the displayed page. These limits bound displayed rows, not database processing or checkpoint-delta size. Related-topic links remain navigation only, not implicit membership or authorization.

- **Unified topic report:** source revisions, knowledge records and evidence links, project workflows and observations, work items, candidate verdicts, bounded behavioral results, self-audits, review history, archived CPU runtime measurements and checkpoint references. Candidate and behavioral rows include indexed evidence currency even when the candidate itself is outside the displayed slice. Results are never promoted to proof of a project repair.
- **Reverse references:** given a canonical SHA-256, show topic links, archived source revisions, dependent knowledge records and historical source/checkpoint references. A change in a registered source does not rewrite the older evidence. Shared canonical source bodies are counted across explicit topic memberships, rather than duplicating bodies.
- **Checkpoint delta:** compare two snapshots from the same topic, listing added and removed source revision IDs, knowledge IDs, related topics and evidence pairs, plus retained counts. A removed reference from a later snapshot is not a deleted archived body. It is not a textual diff or an automatic dependency solver.
- **Evidence labels:** current in the last index, historical base, unavailable base, noncurrent reference or missing evidence. These are not live-disk checks; a file can change before the next observation. Self-audit snapshots have separate latest-per-root-and-engine labels because they may be pinned without an index head. Archived runtime measurements are not assumed to apply to current hardware or weights. The read-only browser escapes content and maintains its existing loopback/token security model.

### v0.13 verification

**205/205 automated tests passed**, including 184 inherited and 21 Atlas tests. `tests-v13.log` records the suite; `test_atlas.py` tests reverse links, stale base/reference evidence, retention of historic passing tests, same-topic checkpoint comparison, bounded reporting, old-schema compatibility, no database creation/mutation, consistent concurrent snapshots, HTML escaping and independence from PyTorch. The isolated installer and migration are recorded in `installer-v13.log`.

`atlas_demo.py` extracted 60 supported files from the supplied !Scale ZIP into a temporary copy, located three witness-pose work items and linked one canonical `src/game-expedition.cpp` revision into !Scale, god. and Animation. Editing that disposable source introduced one replacement source revision; the new checkpoint retained 59 other file references, added one knowledge record and retained two older knowledge records. The original body remained accessible via the two pinned topics, with three dependent knowledge links and three historical checkpoint links. No game files were changed or executed. A separate arithmetic fixture shows a candidate improving 1/3 to 3/3 explicit cases with zero regressions, and the actual v0.13 self-audit covered eight modules with ten maintainability hints. The 15-repeat median !Scale topic report was approximately 2.48 ms on the development machine; this is report latency only, not a before/after speedup, and the test is small. See `atlas-demo-v13.json`. No new neural training, model accuracy, autonomous repair, device control or unattended operation claims.

## Progression list — from Genesis to the intended Seth

These are measured development milestones and test counts, not percentages of intelligence or a forecast of completion. The ten pillars remain the target architecture rather than being replaced by a generic coding-assistant roadmap.

| Release | Milestone | Passing automated tests |
|---|---|---:|
| v0.1 | Original model, tokenizer, training and inference | 7 |
| v0.2 | Expanded training and source-code waypoints | 9 |
| v0.3 | Neural reference retrieval and evidence-linked task checkpoints | 24 |
| v0.4 | Canonical topic graph and local Waypoint Wiki | 40 |
| v0.5 | Automatic observation checkpoints and resumable project monitoring | 57 |
| v0.6 | Hardware discovery, measured CPU tuning and cached inference | 68 |
| v0.7 | Development work items, archived candidate generation and static checks | 92 |
| v0.8 | Explicit behavioral cases, regression detection, reusable test suites and candidate comparison | 121 |
| v0.9 | Reusable diagnostics, improved lexical retrieval, stronger checkpoint validation and evaluator corrections | 142 |
| v0.10 | Balanced neural training, persistent parsed reference catalogs and reduced training projection work | 156 |
| v0.11 | Batched inference, faster indexing and retrieval, lighter source-only runtime and efficient checkpoint queries | 166 |
| v0.12 | Computational self-audit, revision-linked review history, cross-version comparison and hardware inventory refactor | 184 |
| v0.13 | Unified Evidence Atlas, reverse provenance links, indexed evidence currency and checkpoint deltas | 205 |
| v0.14 | Compositional specialist, explicit neural routing and topic-linked adaptive completion | 215 |
| v0.15 | Explicit static reference adaptation, expanded workbench checking and linked candidate archiving | 235 |
| v0.16 | Bounded example-driven program synthesis, goal-directed joins, independent validation and archived behavioral evidence | 258 |
| v0.17 | Cached conditional-branch matching, inverse multiplication and larger bounded expression grammar | 266 |
| v0.18 | Expanded categorized self-audit, static import relationships, revision-linked review dossier and function AST comparison | 285 |
| v0.19 | Revision-bound maintenance plans, transitive impact tracing, test source provenance and candidate delta reviews | 307 |
| v0.20 | Function-level verification mapping and archived test-call prioritization | 322 |
| v0.21 | Bounded arithmetic repair proposals, localized mutations, held-out validation and archived correction evidence | 339 |

## Remaining development: current state, next milestone, ultimate objective

| Pillar | Current development | Next measurable milestone | Ultimate objective |
|---|---|---|---|
| **01. Waypoint Knowledge Architecture** | Operational foundation: canonical bodies, revision references, topic graph, wiki, evidence records, reusable case suites, cached static diagnostics, improved lexical retrieval, persistent parsed reference catalogs, faster set-based lookups, zero-match topic search and unified reverse-reference navigation | Larger-store retrieval, semantic retrieval and memory budget benchmarks | A lifelong, interconnected library of experience with one canonical archived body for each unique content item, accessible through topic links rather than duplicate collections |
| **02. Distributed Hive Intelligence** | Single local host and hardware inventory | Explicit node pairing, authenticated job routing and per-device permissions | Coordinate authorized heterogeneous computers and devices, allocate workloads to the best available hardware, keep independent users' data isolated |
| **03. Expanding Checkpoints** | Automatic observation, immutable evidence-linked task history, stronger snapshot validation, candidate and behavioral-run checkpoints; evidence-linked snapshot comparisons | Dependency-aware resumable work queues, evidence selection, backup/restore and endurance tests | Retain and expand knowledge through work, interruptions, changing hardware and long-running development without losing earlier results |
| **04. Independent Neural Intelligence** | Two original 266,400-parameter checkpoints, general at 10,100 updates and specialist selected at 11,450 (latest 11,600); adaptive neural completion reached 216/342 in v0.14; explicit static reference reuse plus unchanged plain inference reaches 337/342 in v0.15; no pretrained external AI | Larger usable context, broader curriculum and held-out evaluations across languages | Original locally hosted reasoning and learning that can solve increasingly complex tasks, explain uncertainty and use tools and waypoints effectively without cloud AI dependency |
| **05. Embodied Intelligence** | Read-only host hardware inventory; no sensory or physical control | Authorized sensor integrations and simulator-verified device actions | Understand its physical environment through sensory input and coordinate delegated physical systems with observable, fail-safe operation |
| **06. Physical Fabrication** | Concept only | Digital part design, simulation and validated printer workflows | Design, inspect and manufacture useful components, recycle compatible material and help develop tested hardware upgrades |
| **07. Adaptive Hardware Efficiency** | Local CPU tuning, cached inference, hardware-specific performance records, canonical diagnostic reuse; v0.6 measured 1.96x inference speedup and v0.9 measured 6.11x diagnostic-phase speedup; v0.10 measured 22.8x repeated indexed-reference lookup speedup; v0.11 adds bounded batched decoding, roughly 2x initial indexing, 1.92x warm reference lookup, and lighter retrieval-only processing in the development environment | Laptop-specific throughput and energy/thermal measurement, explicit resource budgets and GPU workload placement | Adapt algorithms and workloads to available CPU, GPU, memory, storage, power and distributed resources, maximizing useful verified work per unit of time and energy |
| **08. Software and Device Control** | Read-only observation, reusable static diagnostics, static candidate checking, bounded arithmetic behavior evaluation and improved pure-expression synthesis with conditional branching and inverse multiplication from user-provided examples | Explicit workspace and tool registration, controlled execution and recoverable changes | Use and coordinate authorized software, operating systems, cameras, energy systems, connected devices and machinery through a common interface |
| **09. Accelerated Self-Development** | Curated resumable balanced training, runtime experiments, separate neural/symbolic candidates, retained failures, reproducible case comparisons, cached computational self-audit, revision-bound human review and unified development evidence navigation, shared static reference transfer and explicitly archived symbolic candidates; bounded example-driven synthesis with separate validation suites, archived candidate and behavior evidence; 28-module categorized audit, revision-specific review dossier, static transitive import paths, archived function-level AST deltas, revision-bound maintenance plans with test source evidence and candidate comparison | Repeatable isolated development experiments, independently reviewed test execution and result capture, held-out evaluation, broader regression gates and user-reviewed rollback-capable upgrades | Identify weaknesses, produce and test improvements to its software, tools and learning systems, preserve proven capabilities and accelerate development through accumulated knowledge |
| **10. Continuous Existence** | Restartable observation, resumable training and atomic knowledge transactions | Multi-day load and interruption tests, backup/restore and resource-aware scheduling | Persistent identity, knowledge and work that survive shutdowns, recoveries and migration between authorized devices |

The ultimate objectives are aspirational, not claims of deployed abilities. Seth cannot yet independently fix PenguDroid, autonomously rewrite its own implementation, execute arbitrary repository test suites, coordinate remote devices, or control hardware. Development should preserve explicit authority boundaries, observable operation and recoverability. The goal is increasingly useful verified growth, not an unrestricted self-modifying or permission-acquiring process. Every release must distinguish actual measured improvements from planned features and protect known-good software and knowledge from regressions.

## Historical release comparison (v0.14)

**Overall measured coding benchmark improvement vs v0.13: +27.06% relative** (170 → 216 exact matches on 342 fixed examples; +13.45 percentage points). This does not quantify every architectural capability or general intelligence.


## Historical release statistics (v0.15)

- Parameters per model: 266,400
- Original neural checkpoints: 2 (selected general and specialist)
- Cumulative latest training updates: 11,600
- Neural context: 192 bytes
- Automated tests passed: 235/235
- External AI models: 0
- Fixed combined suite: 337/342

**Overall measured improvement versus v0.14: +56.02% relative** on the fixed coding benchmark using explicit reference adaptation, not a general intelligence estimate.


## Historical release statistics (v0.16)

- Parameters per model: 266,400
- Original neural checkpoints: 2
- Latest cumulative training updates: 11,600 (unchanged)
- Neural context: 192 bytes; symbolic synthesis does not use the neural context
- Automated tests passed: 258/258
- External AI models: 0
- Fixed old suite: 337/342
- New development suite: 40/40; separate audit: 11/12
- Combined release comparison: 377/382 vs 339/382

**Overall measured improvement versus v0.15: +11.21% relative on the combined 382-task suite, not an estimate of general intelligence.**

## Historical release statistics (v0.17)

- Parameters per neural model: 266,400
- Selected original neural models: 2
- Latest cumulative training updates: 11,600 (unchanged)
- Neural context: 192 bytes
- Automated tests: 266/266
- External AI models: 0
- Combined suite: 393/398; synthesis suite: 56/56

**Overall measured improvement versus v0.16: +3.69% relative on the combined benchmark, not general intelligence.**


## Historical release statistics (v0.18)

- Parameters per neural model: 266,400
- Selected original neural models: 2
- Latest cumulative training updates: 11,600 (unchanged)
- Neural context: 192 bytes
- Automated tests: 285/285
- External AI models: 0
- Combined coding and synthesis benchmark: 393/398 (unchanged)
- Designated self-audit modules: 25/25
- Function definitions examined: 261
- Static import relationships: 74

**Overall measured release comparison versus v0.17: +212.5% in audit-module coverage (8 → 25). General coding benchmark change: 0%. No single validated measure of overall intelligence exists.**


## Historical release statistics (v0.19)

- Parameters per neural model: 266,400
- Selected original neural models: 2
- Latest cumulative training updates: 11,600 (unchanged)
- Neural context: 192 bytes
- Automated tests passed: 307/307
- External AI models: 0
- Combined coding and synthesis benchmark: 393/398 (unchanged)
- Designated self-audit modules: 26/26
- Designated test files: 21; test/benchmark helper files: 6
- Static dependency reach on exact v0.18 tree: 74 direct pairs → 306 reachable pairs
- Static module-to-test links on exact v0.19 tree: 82 direct-only → 330 transitive

**Overall measured release-focus comparison versus v0.18: +313.51% static dependency reach on the fixed prior source tree. Coding benchmark change: 0%. Audit module coverage: +4%. This is not a single measure of all capabilities.**


## Historical release statistics (v0.20)

- Parameters per model: 266,400; selected native neural models: 2
- Latest cumulative neural training updates: 11,600 (unchanged); neural context: 192 bytes
- Tests: 322/322 (15 additional, +4.89% test count); external AI models: 0
- Combined coding/synthesis score: 393/398 (unchanged)
- Designated audit modules: 27; test files: 22; helpers: 6
- Recognized named-test hints: 120/218 unique top-level functions
- Initial review shortlist reduction: 97.49% across those matched functions, same v0.20 tree

**Measured release-focus comparison against the previous file-level review method: 97.49% fewer initial review items (27,957 → 701). Coding benchmark change: 0%. No validated single overall intelligence percentage exists.**


## Historical release statistics (v0.21)

- Parameters per model: 266,400; selected original neural models: 2
- Latest cumulative training updates: 11,600 (unchanged); context: 192 bytes
- Tests: 339/339 (17 additional); external AI models: 0
- Combined coding/synthesis score: 393/398 (unchanged)
- Designated audit modules: 28; test files: 23; helpers: 6
- Targeted arithmetic repair: 24/24 validated, 17 local mutations and 7 synthesis fallbacks
- Observed held-out regressions: 0

**Measured release-focus comparison: 29.04% lower median runtime than manually prepared v0.20 synthesis on the same 24 calculation tasks (198.427 → 140.812 ms). Coding benchmark change: 0%. No validated overall intelligence or autonomous self-development completion percentage exists.**


## Current release statistics (v0.22)

- Parameters per model: 266,400; original neural models: 2; training updates: 11,600; context: 192 bytes; external AI models: 0.
- Tests: 355/355 (+16); combined prior coding benchmark: 393/398 (unchanged).
- Finite-domain review: 13,590/13,590 checks across 24 repair tasks, with zero observed regressions.
- Targeted incomplete-example demonstrations: 8/8 mismatches found versus 0/8 previously detected.
- **Release-focus comparison: +784.77% validation-case count relative to the prior 1,536-case held-out workload. Different input sets, independent reference supplied, not overall intelligence or autonomy.**
