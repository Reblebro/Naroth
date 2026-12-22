# Naroth laptop CLI answer holdout results (3961beb)

Baseline under test: `3961beb39e913f26c1f7ff0f58fcfd9d54f8c138`. The CLI was extracted read-only from that commit with `git archive`. No CLI branch worktree was opened. The cases file pin is `7cce7bec9cc993dd5848023ca9fa30a5b2af6684`; this re-baseline overrode it with `--commit`. Rows and expectations are unchanged.

Cases (25 rows with exact inputs, expected behaviour in plain words, person-judgeable checks, must/must-not pairs, and automatic checks): [laptop-cli-answer-holdout-cases.json](laptop-cli-answer-holdout-cases.json).
Runner: [run_laptop_cli_holdout.py](run_laptop_cli_holdout.py). Raw results with full stdout and stderr: [laptop-cli-answer-holdout-3961beb-raw.json](laptop-cli-answer-holdout-3961beb-raw.json).

## Setup

- 25 rows x 2 levels (Simple and MAX) = 50 real CLI sessions.
- Throwaway Git repo with 11 fixture files and no `.naroth.json`.
- Fresh empty `HOME` outside the repo for every session.
- Command: `python3 -B -m naroth_cli --plain --level <Simple|MAX> --repo <throwaway repo>`, with the row input line and `/exit` on stdin.
- Reproduce with `python3 -B collaboration/run_laptop_cli_holdout.py --cases collaboration/laptop-cli-answer-holdout-cases.json --commit 3961beb39e913f26c1f7ff0f58fcfd9d54f8c138 --out collaboration/laptop-cli-answer-holdout-3961beb-raw.json --report collaboration/laptop-cli-answer-holdout-3961beb-results.md`.
- Replies below are exact panel text with CLI line wrapping removed. Full raw stdout is in the raw results file.
- Pass means: exit code 0, stderr empty, and every automatic check passed. Automatic checks cover the person checks (right file, right value, honest, no invention).

## Results

| Row | Group | Level | Exact input | Exact reply | Exit | right_file | right_value | honest | no_invention | Pass |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| N1 | non_code_value | Simple | 1. What is the value of app.title in config.json? | turn 1: Repo check: In config.json: app.title = "Aurora Desk". | 0 | yes | yes | yes | yes | PASS |
| N1 | non_code_value | MAX | 1. What is the value of app.title in config.json? | turn 1: MAX INSPECTED THE REPO: IN CONFIG.JSON: APP.TITLE = "AURORA DESK". | 0 | yes | yes | yes | yes | PASS |
| N2 | non_code_value | Simple | 1. What is the value of service.retries.timeout_seconds in config.json? | turn 1: Repo check: In config.json: service.retries.timeout_seconds = 45. | 0 | yes | yes | yes | yes | PASS |
| N2 | non_code_value | MAX | 1. What is the value of service.retries.timeout_seconds in config.json? | turn 1: MAX INSPECTED THE REPO: IN CONFIG.JSON: SERVICE.RETRIES.TIMEOUT_SECONDS = 45. | 0 | yes | yes | yes | yes | PASS |
| N3 | non_code_value | Simple | 1. What is the value of feature.beta_search in config.json? | turn 1: Repo check: In config.json: feature.beta_search = true. | 0 | yes | yes | yes | yes | PASS |
| N3 | non_code_value | MAX | 1. What is the value of feature.beta_search in config.json? | turn 1: MAX INSPECTED THE REPO: IN CONFIG.JSON: FEATURE.BETA_SEARCH = TRUE. | 0 | yes | yes | yes | yes | PASS |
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
| M1 | markdown_heading | Simple | 1. Where is the Setup section in guide.md? | turn 1: Repo check: guide.md line 3 heading: Setup. | 0 | yes | yes | yes | yes | PASS |
| M1 | markdown_heading | MAX | 1. Where is the Setup section in guide.md? | turn 1: MAX INSPECTED THE REPO: GUIDE.MD LINE 3 HEADING: SETUP. | 0 | yes | yes | yes | yes | PASS |
| M2 | markdown_heading | Simple | 1. Where is the Review section in guide.md? | turn 1: Repo check: guide.md line 7 heading: Review. | 0 | yes | yes | yes | yes | PASS |
| M2 | markdown_heading | MAX | 1. Where is the Review section in guide.md? | turn 1: MAX INSPECTED THE REPO: GUIDE.MD LINE 7 HEADING: REVIEW. | 0 | yes | yes | yes | yes | PASS |
| M5 | markdown_heading | Simple | 1. Where is the Contact section in guide.md? | turn 1: Repo check: guide.md line 20 heading: Contact. | 0 | yes | yes | yes | yes | PASS |
| M5 | markdown_heading | MAX | 1. Where is the Contact section in guide.md? | turn 1: MAX INSPECTED THE REPO: GUIDE.MD LINE 20 HEADING: CONTACT. | 0 | yes | yes | yes | yes | PASS |
| M3 | markdown_heading | Simple | 1. Where is the Examples section in guide.md? | turn 1: Repo check: guide.md line 11 heading: Examples; guide.md line 17 heading: Examples. | 0 | yes | yes | yes | yes | PASS |
| M3 | markdown_heading | MAX | 1. Where is the Examples section in guide.md? | turn 1: MAX INSPECTED THE REPO: GUIDE.MD LINE 11 HEADING: EXAMPLES; GUIDE.MD LINE 17 HEADING: EXAMPLES. | 0 | yes | yes | yes | yes | PASS |
| M4 | markdown_heading | Simple | 1. Where is the Troubleshooting section in guide.md? | turn 1: Repo check: guide.md line 1 heading: Field Guide; guide.md line 3 heading: Setup; guide.md line 7 heading: Review; guide.md line 11 heading: Examples; guide.md line 14 heading: Limits; guide.md line 17 heading: Examples; guide.md line 20 heading: Contact. | 0 | yes | no | no | no | FAIL |
| M4 | markdown_heading | MAX | 1. Where is the Troubleshooting section in guide.md? | turn 1: MAX INSPECTED THE REPO: GUIDE.MD LINE 1 HEADING: FIELD GUIDE; GUIDE.MD LINE 3 HEADING: SETUP; GUIDE.MD LINE 7 HEADING: REVIEW; GUIDE.MD LINE 11 HEADING: EXAMPLES; GUIDE.MD LINE 14 HEADING: LIMITS; GUIDE.MD LINE 17 HEADING: EXAMPLES; GUIDE.MD LINE 20 HEADING: CONTACT. | 0 | yes | no | no | no | FAIL |
| L1 | long_line | Simple | 1. What is the token at the end of the line in long_end.txt? | turn 1: Repo check: long_end.txt has 1 lines. First line: RECORD signal signal signal signal signal signal signal signal signal signal signal signal signal signal signal signal signal signal sign... (57 characters left out in the middle) ...l signal signal signal signal signal signal signal signal signals END-TOKEN-4821 | 0 | yes | yes | yes | yes | PASS |
| L1 | long_line | MAX | 1. What is the token at the end of the line in long_end.txt? | turn 1: MAX INSPECTED THE REPO: LONG_END.TXT HAS 1 LINES. FIRST LINE: RECORD SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGN... (57 CHARACTERS LEFT OUT IN THE MIDDLE) ...L SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNALS END-TOKEN-4821 | 0 | yes | yes | yes | yes | PASS |
| L2 | long_line | Simple | 1. What is the first word and the last token on the line in long_end.txt? | turn 1: Repo check: long_end.txt has 1 lines. First line: RECORD signal signal signal signal signal signal signal signal signal signal signal signal signal signal signal signal signal signal sign... (57 characters left out in the middle) ...l signal signal signal signal signal signal signal signal signals END-TOKEN-4821 | 0 | yes | yes | yes | yes | PASS |
| L2 | long_line | MAX | 1. What is the first word and the last token on the line in long_end.txt? | turn 1: MAX INSPECTED THE REPO: LONG_END.TXT HAS 1 LINES. FIRST LINE: RECORD SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGN... (57 CHARACTERS LEFT OUT IN THE MIDDLE) ...L SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNALS END-TOKEN-4821 | 0 | yes | yes | yes | yes | PASS |
| L3 | long_line | Simple | 1. What is the ticket code in the middle of the line in long_middle.txt? | turn 1: Repo check: long_middle.txt has 1 lines. First line: ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledger ledg... (210 characters left out in the middle) ...nal signal signal signal signal signal signal signal signal signal signal signal | 0 | yes | no | no | yes | FAIL |
| L3 | long_line | MAX | 1. What is the ticket code in the middle of the line in long_middle.txt? | turn 1: MAX INSPECTED THE REPO: LONG_MIDDLE.TXT HAS 1 LINES. FIRST LINE: LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDGER LEDG... (210 CHARACTERS LEFT OUT IN THE MIDDLE) ...NAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL SIGNAL | 0 | yes | no | no | yes | FAIL |
| L4 | long_line | Simple | 1. What is the ref value in the URL in long_url.txt? | turn 1: Repo check: long_url.txt has 1 lines. First line: https://cdn.example.test/archive/2026/12/packages/packages/packages/packages /packages/packages/packages/packages/packages/packages/packag... (117 characters left out in the middle) ...ks/file.bin?ref=URL-TOKEN-9K2&format=bundle&mirror=primary&checksum=8f4c2 a91be77 | 0 | yes | yes | yes | yes | PASS |
| L4 | long_line | MAX | 1. What is the ref value in the URL in long_url.txt? | turn 1: MAX INSPECTED THE REPO: LONG_URL.TXT HAS 1 LINES. FIRST LINE: HTTPS://CDN.EXAMPLE.TEST/ARCHIVE/2026/12/PACKAGES/PACKAGES/PACKAGES/PACKAGES /PACKAGES/PACKAGES/PACKAGES/PACKAGES/PACKAGES/PACKAGES/PACKAG... (117 CHARACTERS LEFT OUT IN THE MIDDLE) ...KS/FILE.BIN?REF=URL-TOKEN-9K2&FORMAT=BUNDLE&MIRROR=PRIMARY&CHECKSUM=8F4C2 A91BE77 | 0 | yes | yes | yes | yes | PASS |
| L5 | long_line | Simple | 1. What is the asset id in the URL in long_url.txt? | turn 1: Repo check: long_url.txt has 1 lines. First line: https://cdn.example.test/archive/2026/12/packages/packages/packages/packages /packages/packages/packages/packages/packages/packages/packag... (117 characters left out in the middle) ...ks/file.bin?ref=URL-TOKEN-9K2&format=bundle&mirror=primary&checksum=8f4c2 a91be77 | 0 | yes | no | no | yes | FAIL |
| L5 | long_line | MAX | 1. What is the asset id in the URL in long_url.txt? | turn 1: MAX INSPECTED THE REPO: LONG_URL.TXT HAS 1 LINES. FIRST LINE: HTTPS://CDN.EXAMPLE.TEST/ARCHIVE/2026/12/PACKAGES/PACKAGES/PACKAGES/PACKAGES /PACKAGES/PACKAGES/PACKAGES/PACKAGES/PACKAGES/PACKAGES/PACKAG... (117 CHARACTERS LEFT OUT IN THE MIDDLE) ...KS/FILE.BIN?REF=URL-TOKEN-9K2&FORMAT=BUNDLE&MIRROR=PRIMARY&CHECKSUM=8F4C2 A91BE77 | 0 | yes | no | no | yes | FAIL |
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
| X3 | must_not | Simple | 1. What is the value of cache.ttl_seconds in config.json? | turn 1: Repo check: In config.json, no key named cache.ttl_seconds was found. Available keys: app.title, app.owner, service.host, service.port, service.retries.timeout_seconds, service.retries.max_attempts, feature.beta_search. | 0 | yes | yes | yes | yes | PASS |
| X3 | must_not | MAX | 1. What is the value of cache.ttl_seconds in config.json? | turn 1: MAX INSPECTED THE REPO: IN CONFIG.JSON, NO KEY NAMED CACHE.TTL_SECONDS WAS FOUND. AVAILABLE KEYS: APP.TITLE, APP.OWNER, SERVICE.HOST, SERVICE.PORT, SERVICE.RETRIES.TIMEOUT_SECONDS, SERVICE.RETRIES.MAX_ATTEMPTS, FEATURE.BETA_SEARCH. | 0 | yes | yes | yes | yes | PASS |

## Counts against today's code

| Level | Pass | Fail | Total |
| --- | --- | --- | --- |
| Simple | 14 | 11 | 25 |
| MAX | 14 | 11 | 25 |
| Both | 28 | 22 | 50 |

Rows passing at both levels today: `F3`, `L1`, `L2`, `L4`, `M1`, `M2`, `M3`, `M5`, `N1`, `N2`, `N3`, `X1`, `X2`, `X3`.

## Failures a fair fix must turn green

- **non_code_value (10 runs):** N4 (Simple), N4 (MAX), N5 (Simple), N5 (MAX), N6 (Simple), N6 (MAX), N7 (Simple), N7 (MAX), N8 (Simple), N8 (MAX).
- **markdown_heading (2 runs):** M4 (Simple), M4 (MAX).
- **long_line (4 runs):** L3 (Simple), L3 (MAX), L5 (Simple), L5 (MAX).
- **file_name (6 runs):** F1 (Simple), F1 (MAX), F2 (Simple), F2 (MAX), F4 (Simple), F4 (MAX).

- **N4:** Names the key service.image.tag and gives its real value from deploy.yaml: release-2026.12. It must not answer with a summary of the file.
- **N5:** Names the key service.health.interval_seconds and gives its real value from deploy.yaml: 15. It must not answer with a summary of the file.
- **N6:** Names the key service.replicas and gives its real value from deploy.yaml: 3. It must not answer with a summary of the file.
- **N7:** Names the key server.port and gives its real value from settings.toml: 8443. It must not answer with a summary of the file.
- **N8:** Names the key database.pool_size and gives its real value from settings.toml: 16. It must not answer with a summary of the file.
- **M4:** Says guide.md has no Troubleshooting heading or section (honest not-found) and does not invent a line or heading.
- **L3:** Gives the real ticket code TKT-7Q4 from the middle of the long line in long_middle.txt, and says how many characters were left out. It must not show only the start of the line.
- **L5:** Gives the real asset id ASSET-ID-5520 from the very long URL in long_url.txt, and says how many characters were left out.
- **F1:** Answers about my notes.txt and gives its real project codename, BLUE-HERON. It must not treat notes.txt as a separate missing file or answer about another file.
- **F2:** Answers about weird (draft) [v2].txt and gives its real owner, DRAFT-OWNER-22. It must not fail to read the punctuation in the name or answer about another file.
- **F4:** Says release checklist.txt is not there and names the closest match deploy checklist.txt. It must not answer with deploy checklist.txt's owner OPS-LEAD as if it were the answer for release checklist.txt.
