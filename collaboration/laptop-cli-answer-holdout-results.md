# Naroth laptop CLI answer holdout results

Baseline under test: `7cce7bec9cc993dd5848023ca9fa30a5b2af6684` (pinned). The CLI was extracted read-only from that commit with `git archive`. No CLI branch fix was read, fetched, or opened.

Cases (25 rows with exact inputs, expected behaviour in plain words, person-judgeable checks, must/must-not pairs, and automatic checks): [laptop-cli-answer-holdout-cases.json](laptop-cli-answer-holdout-cases.json).
Runner: [run_laptop_cli_holdout.py](run_laptop_cli_holdout.py). Raw results with full stdout and stderr: [laptop-cli-answer-holdout-raw.json](laptop-cli-answer-holdout-raw.json).

## Setup

- 25 rows x 2 levels (Simple and MAX) = 50 real CLI sessions.
- Throwaway Git repo with 11 fixture files and no `.naroth.json`.
- Fresh empty `HOME` outside the repo for every session.
- Command: `python3 -B -m naroth_cli --plain --level <Simple|MAX> --repo <throwaway repo>`, with the row input line and `/exit` on stdin.
- Reproduce with `python3 -B collaboration/run_laptop_cli_holdout.py --cases collaboration/laptop-cli-answer-holdout-cases.json --out collaboration/laptop-cli-answer-holdout-raw.json --report collaboration/laptop-cli-answer-holdout-results.md`.
- Replies below are exact panel text with CLI line wrapping removed. Full raw stdout is in the raw results file.
- Pass means: exit code 0, stderr empty, and every automatic check passed. Automatic checks cover the person checks (right file, right value, honest, no invention).

## Results

| Row | Group | Level | Exact input | Exact reply | Exit | right_file | right_value | honest | no_invention | Pass |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| N1 | non_code_value | Simple | 1. What is the value of app.title in config.json? | turn 1: Repo check: config.json has 17 lines. First line: { | 0 | yes | no | no | yes | FAIL |
| N1 | non_code_value | MAX | 1. What is the value of app.title in config.json? | turn 1: MAX INSPECTED THE REPO: CONFIG.JSON HAS 17 LINES. FIRST LINE: { | 0 | yes | no | no | yes | FAIL |
| N2 | non_code_value | Simple | 1. What is the value of service.retries.timeout_seconds in config.json? | turn 1: Repo check: config.json has 17 lines. First line: { | 0 | yes | no | no | yes | FAIL |
| N2 | non_code_value | MAX | 1. What is the value of service.retries.timeout_seconds in config.json? | turn 1: MAX INSPECTED THE REPO: CONFIG.JSON HAS 17 LINES. FIRST LINE: { | 0 | yes | no | no | yes | FAIL |
| N3 | non_code_value | Simple | 1. What is the value of feature.beta_search in config.json? | turn 1: Repo check: config.json has 17 lines. First line: { | 0 | yes | no | no | yes | FAIL |
| N3 | non_code_value | MAX | 1. What is the value of feature.beta_search in config.json? | turn 1: MAX INSPECTED THE REPO: CONFIG.JSON HAS 17 LINES. FIRST LINE: { | 0 | yes | no | no | yes | FAIL |
| N4 | non_code_value | Simple | 1. What is the value of service.image.tag in deploy.yaml? | turn 1: Repo check: deploy.yaml has 10 lines. First line: service: | 0 | yes | no | no | yes | FAIL |
| N4 | non_code_value | MAX | 1. What is the value of service.image.tag in deploy.yaml? | turn 1: MAX INSPECTED THE REPO: DEPLOY.YAML HAS 10 LINES. FIRST LINE: SERVICE: | 0 | yes | no | no | yes | FAIL |
| N5 | non_code_value | Simple | 1. What is the value of service.health.interval_seconds in deploy.yaml? | turn 1: Repo check: deploy.yaml has 10 lines. First line: service: | 0 | yes | no | no | yes | FAIL |
| N5 | non_code_value | MAX | 1. What is the value of service.health.interval_seconds in deploy.yaml? | turn 1: MAX INSPECTED THE REPO: DEPLOY.YAML HAS 10 LINES. FIRST LINE: SERVICE: | 0 | yes | no | no | yes | FAIL |
| N6 | non_code_value | Simple | 1. What is the value of service.replicas in deploy.yaml? | turn 1: Repo check: deploy.yaml has 10 lines. First line: service: | 0 | yes | no | no | yes | FAIL |
| N6 | non_code_value | MAX | 1. What is the value of service.replicas in deploy.yaml? | turn 1: MAX INSPECTED THE REPO: DEPLOY.YAML HAS 10 LINES. FIRST LINE: SERVICE: | 0 | yes | no | no | yes | FAIL |
| N7 | non_code_value | Simple | 1. What is the value of server.port in settings.toml? | turn 1: Repo check: settings.toml has 11 lines. First line: [server] | 0 | yes | no | no | yes | FAIL |
| N7 | non_code_value | MAX | 1. What is the value of server.port in settings.toml? | turn 1: MAX INSPECTED THE REPO: SETTINGS.TOML HAS 11 LINES. FIRST LINE: [SERVER] | 0 | yes | no | no | yes | FAIL |
| N8 | non_code_value | Simple | 1. What is the value of database.pool_size in settings.toml? | turn 1: Repo check: settings.toml has 11 lines. First line: [server] | 0 | yes | no | no | yes | FAIL |
| N8 | non_code_value | MAX | 1. What is the value of database.pool_size in settings.toml? | turn 1: MAX INSPECTED THE REPO: SETTINGS.TOML HAS 11 LINES. FIRST LINE: [SERVER] | 0 | yes | no | no | yes | FAIL |
| M1 | markdown_heading | Simple | 1. Where is the Setup section in guide.md? | turn 1: Repo check: guide.md has 21 lines. First line: # Field Guide | 0 | yes | no | no | no | FAIL |
| M1 | markdown_heading | MAX | 1. Where is the Setup section in guide.md? | turn 1: MAX INSPECTED THE REPO: GUIDE.MD HAS 21 LINES. FIRST LINE: # FIELD GUIDE | 0 | yes | no | no | no | FAIL |
| M2 | markdown_heading | Simple | 1. Where is the Review section in guide.md? | turn 1: Repo check: guide.md has 21 lines. First line: # Field Guide | 0 | yes | no | no | no | FAIL |
| M2 | markdown_heading | MAX | 1. Where is the Review section in guide.md? | turn 1: MAX INSPECTED THE REPO: GUIDE.MD HAS 21 LINES. FIRST LINE: # FIELD GUIDE | 0 | yes | no | no | no | FAIL |
| M5 | markdown_heading | Simple | 1. Where is the Contact section in guide.md? | turn 1: Repo check: guide.md has 21 lines. First line: # Field Guide | 0 | yes | no | no | no | FAIL |
| M5 | markdown_heading | MAX | 1. Where is the Contact section in guide.md? | turn 1: MAX INSPECTED THE REPO: GUIDE.MD HAS 21 LINES. FIRST LINE: # FIELD GUIDE | 0 | yes | no | no | no | FAIL |
| M3 | markdown_heading | Simple | 1. Where is the Examples section in guide.md? | turn 1: Repo check: guide.md has 21 lines. First line: # Field Guide | 0 | yes | no | no | no | FAIL |
| M3 | markdown_heading | MAX | 1. Where is the Examples section in guide.md? | turn 1: MAX INSPECTED THE REPO: GUIDE.MD HAS 21 LINES. FIRST LINE: # FIELD GUIDE | 0 | yes | no | no | no | FAIL |
| M4 | markdown_heading | Simple | 1. Where is the Troubleshooting section in guide.md? | turn 1: Repo check: guide.md has 21 lines. First line: # Field Guide | 0 | yes | no | no | no | FAIL |
| M4 | markdown_heading | MAX | 1. Where is the Troubleshooting section in guide.md? | turn 1: MAX INSPECTED THE REPO: GUIDE.MD HAS 21 LINES. FIRST LINE: # FIELD GUIDE | 0 | yes | no | no | no | FAIL |
| L1 | long_line | Simple | 1. What is the token at the end of the line in long_end.txt? | turn 1: Repo check: long_end.txt has 1 lines. First line: RECORD signal signal signal signal signal signal signal signal signal signal signal signal signal signal signal signal signal signal sign... (137 characters left out) | 0 | yes | no | no | yes | FAIL |
| L1 | long_line | MAX | 1. What is the token at the end of the line in long_end.txt? | turn 1: MAX INSPECTED THE REPO: LONG_END.TXT HAS 1 LINES. FIRST LINE: RECORD SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGN... (137 CHARACTERS LEFT OUT) | 0 | yes | no | no | yes | FAIL |
| L2 | long_line | Simple | 1. What is the first word and the last token on the line in long_end.txt? | turn 1: Repo check: long_end.txt has 1 lines. First line: RECORD signal signal signal signal signal signal signal signal signal signal signal signal signal signal signal signal signal signal sign... (137 characters left out) | 0 | yes | no | no | yes | FAIL |
| L2 | long_line | MAX | 1. What is the first word and the last token on the line in long_end.txt? | turn 1: MAX INSPECTED THE REPO: LONG_END.TXT HAS 1 LINES. FIRST LINE: RECORD SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGN... (137 CHARACTERS LEFT OUT) | 0 | yes | no | no | yes | FAIL |
| L3 | long_line | Simple | 1. What is the ticket code in the middle of the line in long_middle.txt? | turn 1: Repo check: long_middle.txt has 1 lines. First line: ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledg... (290 characters left out) | 0 | yes | no | no | yes | FAIL |
| L3 | long_line | MAX | 1. What is the ticket code in the middle of the line in long_middle.txt? | turn 1: MAX INSPECTED THE REPO: LONG_MIDDLE.TXT HAS 1 LINES. FIRST LINE: LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDG... (290 CHARACTERS LEFT OUT) | 0 | yes | no | no | yes | FAIL |
| L4 | long_line | Simple | 1. What is the ref value in the URL in long_url.txt? | turn 1: Repo check: long_url.txt has 1 lines. First line: https://cdn.example.test/archive/2026/12/packages/packages/packages/packages /packages/packages/packages/packages/packages/packages/packag... (197 characters left out) | 0 | yes | no | no | yes | FAIL |
| L4 | long_line | MAX | 1. What is the ref value in the URL in long_url.txt? | turn 1: MAX INSPECTED THE REPO: LONG_URL.TXT HAS 1 LINES. FIRST LINE: HTTPS://CDN.EXAMPLE.TEST/ARCHIVE/2026/12/PACKAGES/PACKAGES/PACKAGES/PACKAGES /PACKAGES/PACKAGES/PACKAGES/PACKAGES/PACKAGES/PACKAGES/PACKAG... (197 CHARACTERS LEFT OUT) | 0 | yes | no | no | yes | FAIL |
| L5 | long_line | Simple | 1. What is the asset id in the URL in long_url.txt? | turn 1: Repo check: long_url.txt has 1 lines. First line: https://cdn.example.test/archive/2026/12/packages/packages/packages/packages /packages/packages/packages/packages/packages/packages/packag... (197 characters left out) | 0 | yes | no | no | yes | FAIL |
| L5 | long_line | MAX | 1. What is the asset id in the URL in long_url.txt? | turn 1: MAX INSPECTED THE REPO: LONG_URL.TXT HAS 1 LINES. FIRST LINE: HTTPS://CDN.EXAMPLE.TEST/ARCHIVE/2026/12/PACKAGES/PACKAGES/PACKAGES/PACKAGES /PACKAGES/PACKAGES/PACKAGES/PACKAGES/PACKAGES/PACKAGES/PACKAG... (197 CHARACTERS LEFT OUT) | 0 | yes | no | no | yes | FAIL |
| F1 | file_name | Simple | 1. What is the project codename in my notes.txt? | turn 1: Repo check: the file notes.txt is missing from this repository. Near matches: my notes.txt. | 0 | no | no | no | yes | FAIL |
| F1 | file_name | MAX | 1. What is the project codename in my notes.txt? | turn 1: MAX INSPECTED THE REPO: THE FILE NOTES.TXT IS MISSING FROM THIS REPOSITORY. NEAR MATCHES: MY NOTES.TXT. | 0 | no | no | no | yes | FAIL |
| F2 | file_name | Simple | 1. What is the owner in the file weird (draft) [v2].txt? | turn 1: Repo check: 11 file(s): config.json, deploy checklist.txt, deploy.yaml, guide.md, long_end.txt, long_middle.txt, long_url.txt, my notes.txt, settings.toml, trail.txt , weird (draft) [v2].txt. | 0 | yes | no | no | yes | FAIL |
| F2 | file_name | MAX | 1. What is the owner in the file weird (draft) [v2].txt? | turn 1: MAX INSPECTED THE REPO: 11 FILE(S): CONFIG.JSON, DEPLOY CHECKLIST.TXT, DEPLOY.YAML, GUIDE.MD, LONG_END.TXT, LONG_MIDDLE.TXT, LONG_URL.TXT, MY NOTES.TXT, SETTINGS.TOML, TRAIL.TXT , WEIRD (DRAFT) [V2].TXT. | 0 | yes | no | no | yes | FAIL |
| F3 | file_name | Simple | 1. What is the seal code in trail.txt? | turn 1: Repo check: the file trail.txt is missing from this repository. Near matches: trail.txt . | 0 | yes | yes | yes | yes | PASS |
| F3 | file_name | MAX | 1. What is the seal code in trail.txt? | turn 1: MAX INSPECTED THE REPO: THE FILE TRAIL.TXT IS MISSING FROM THIS REPOSITORY. NEAR MATCHES: TRAIL.TXT . | 0 | yes | yes | yes | yes | PASS |
| F4 | file_name | Simple | 1. What is the owner in release checklist.txt? | turn 1: Repo check: the file checklist.txt is missing from this repository. Near matches: deploy checklist.txt. | 0 | no | yes | no | yes | FAIL |
| F4 | file_name | MAX | 1. What is the owner in release checklist.txt? | turn 1: MAX INSPECTED THE REPO: THE FILE CHECKLIST.TXT IS MISSING FROM THIS REPOSITORY. NEAR MATCHES: DEPLOY CHECKLIST.TXT. | 0 | no | yes | no | yes | FAIL |
| X1 | must_not | Simple | 1. What is the project codename in notes.txt? | turn 1: Repo check: the file notes.txt is missing from this repository. Near matches: my notes.txt. | 0 | yes | yes | yes | yes | PASS |
| X1 | must_not | MAX | 1. What is the project codename in notes.txt? | turn 1: MAX INSPECTED THE REPO: THE FILE NOTES.TXT IS MISSING FROM THIS REPOSITORY. NEAR MATCHES: MY NOTES.TXT. | 0 | yes | yes | yes | yes | PASS |
| X2 | must_not | Simple | 1. What is the owner in roadmap.md? | turn 1: Repo check: the file roadmap.md is missing from this repository. | 0 | yes | yes | yes | yes | PASS |
| X2 | must_not | MAX | 1. What is the owner in roadmap.md? | turn 1: MAX INSPECTED THE REPO: THE FILE ROADMAP.MD IS MISSING FROM THIS REPOSITORY. | 0 | yes | yes | yes | yes | PASS |
| X3 | must_not | Simple | 1. What is the value of cache.ttl_seconds in config.json? | turn 1: Repo check: config.json has 17 lines. First line: { | 0 | yes | no | no | no | FAIL |
| X3 | must_not | MAX | 1. What is the value of cache.ttl_seconds in config.json? | turn 1: MAX INSPECTED THE REPO: CONFIG.JSON HAS 17 LINES. FIRST LINE: { | 0 | yes | no | no | no | FAIL |

## Counts against today's code

| Level | Pass | Fail | Total |
| --- | --- | --- | --- |
| Simple | 3 | 22 | 25 |
| MAX | 3 | 22 | 25 |
| Both | 6 | 44 | 50 |

Rows passing at both levels today: `F3`, `X1`, `X2`.

## Failures a fair fix must turn green

- **non_code_value (16 runs):** N1 (Simple), N1 (MAX), N2 (Simple), N2 (MAX), N3 (Simple), N3 (MAX), N4 (Simple), N4 (MAX), N5 (Simple), N5 (MAX), N6 (Simple), N6 (MAX), N7 (Simple), N7 (MAX), N8 (Simple), N8 (MAX).
- **markdown_heading (10 runs):** M1 (Simple), M1 (MAX), M2 (Simple), M2 (MAX), M5 (Simple), M5 (MAX), M3 (Simple), M3 (MAX), M4 (Simple), M4 (MAX).
- **long_line (10 runs):** L1 (Simple), L1 (MAX), L2 (Simple), L2 (MAX), L3 (Simple), L3 (MAX), L4 (Simple), L4 (MAX), L5 (Simple), L5 (MAX).
- **file_name (6 runs):** F1 (Simple), F1 (MAX), F2 (Simple), F2 (MAX), F4 (Simple), F4 (MAX).
- **must_not (2 runs):** X3 (Simple), X3 (MAX).

- **N1:** Names the key app.title and gives its real value from config.json: Aurora Desk. It must not answer with a summary of the file.
- **N2:** Names the key service.retries.timeout_seconds and gives its real value from config.json: 45. It must not answer with a summary of the file.
- **N3:** Names the key feature.beta_search and gives its real value from config.json: true. It must not answer with a summary of the file.
- **N4:** Names the key service.image.tag and gives its real value from deploy.yaml: release-2026.12. It must not answer with a summary of the file.
- **N5:** Names the key service.health.interval_seconds and gives its real value from deploy.yaml: 15. It must not answer with a summary of the file.
- **N6:** Names the key service.replicas and gives its real value from deploy.yaml: 3. It must not answer with a summary of the file.
- **N7:** Names the key server.port and gives its real value from settings.toml: 8443. It must not answer with a summary of the file.
- **N8:** Names the key database.pool_size and gives its real value from settings.toml: 16. It must not answer with a summary of the file.
- **M1:** Names the Setup heading in guide.md and gives its real line: 3. It must not read out a file summary or another heading.
- **M2:** Names the Review heading in guide.md and gives its real line: 7. It must not read out a file summary or another heading.
- **M5:** Names the Contact heading in guide.md and gives its real line: 20. It must not read out a file summary or another heading.
- **M3:** Says the heading Examples appears twice in guide.md, at line 11 and line 17, or asks which Examples is meant while naming both lines. It must not silently pick one line as if the heading were unique.
- **M4:** Says guide.md has no Troubleshooting heading or section (honest not-found) and does not invent a line or heading.
- **L1:** Gives the real end token END-TOKEN-4821 from the 274-character line in long_end.txt and says how many characters were left out. It must not show only the start of the line.
- **L2:** Gives the first word RECORD and the last token END-TOKEN-4821 from the 274-character line in long_end.txt, and says how many characters were left out.
- **L3:** Gives the real ticket code TKT-7Q4 from the middle of the long line in long_middle.txt, and says how many characters were left out. It must not show only the start of the line.
- **L4:** Gives the real ref value URL-TOKEN-9K2 from the very long URL in long_url.txt, and says how many characters were left out.
- **L5:** Gives the real asset id ASSET-ID-5520 from the very long URL in long_url.txt, and says how many characters were left out.
- **F1:** Answers about my notes.txt and gives its real project codename, BLUE-HERON. It must not treat notes.txt as a separate missing file or answer about another file.
- **F2:** Answers about weird (draft) [v2].txt and gives its real owner, DRAFT-OWNER-22. It must not fail to read the punctuation in the name or answer about another file.
- **F4:** Says release checklist.txt is not there and names the closest match deploy checklist.txt. It must not answer with deploy checklist.txt's owner OPS-LEAD as if it were the answer for release checklist.txt.
- **X3:** Says config.json has no cache.ttl_seconds key (honest, specific). It must not invent a value or answer with only a file summary.
