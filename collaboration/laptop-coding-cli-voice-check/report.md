# Five-level voice check at `c601b271`

## Method and baseline

- Supplied baseline: `c601b27138b138b29cfcb025de718acfe0d4bffe` (`Refuse unnamed targets and make task replies honest`, child of `3961beb39e913f26c1f7ff0f58fcfd9d54f8c138`). The object exists locally and is newer than the fetched `main` head `da71b3e4f8120b3f9249ac35601e5718f8a3ba2f` (2026-12-08), so this check uses `c601b271` as requested. `work/laptop-coding-cli` was not opened.
- Target CLI: `/tmp/naroth-voice-w7-24405f95/target/bin/naroth` (unpacked from `c601b271`).
- Every run used stdin pipe input, `--plain`, `COLUMNS=120`, `NO_COLOR=1`, `TERM=dumb`, and a fresh `HOME`. Every run also used a fresh Git fixture repo with `.naroth.json` (`python3 -m unittest -q`), buggy `calc.py` (`add` returns `a - b`), `names.py` (`load`, `reload_data`), mixed-case `MixedCase.py` (`addNumbers`), a mixed-case `README.md`, and empty secret-shaped files (`.env`, `settings.py`, `config.py`). No real secrets were used.
- Raw stdout/stderr, inputs and run metadata are in `captures/<run>/`. Parsed logical replies are in `captures/parsed.json`.
- Re-run: `python3 collaboration/laptop-coding-cli-voice-check/run_voice_check.py`.
- Runs captured: 14 (`startup-<level>` and `core-<level>` for all five levels, `switch`, `max-case`, `task-ultra`, `task-max`). All exited 0 with empty stderr except the three runs that executed a task (`max-case`, `task-ultra`, `task-max`), whose stderr contained only the expected planner line and Docker-missing test notice.

## 1. Startup greeting

At startup the CLI prints a level banner, a launch panel and a status line. All five launch panels name the level and the repo. The panel body is mostly the same system copy for every level; only the title, hint, one git phrase and MAX's extra `MAX IS READY` differ.

| Level | Panel title | Names level? | Names repo? | Speaks in its own voice? |
|---|---|---|---|---|
| Simple | `OMNIVARETH CHAT // Simple` | Yes | Yes | Barely: `hint: type a task, or use /repos, /level, /help.` The rest is shared system text. |
| Smart | `OMNIVARETH CHAT` | Yes, in body only | Yes | Barely: friendly hint only. The title does not even include `// Smart`. |
| Super | `OMNIVARETH CHAT // Super` | Yes | Yes | Barely: `hint: give me a task, or hit /repos, /level, /help.` |
| Ultra | `OMNIVARETH CHAT // Ultra` | Yes | Yes | Barely: `hint: enter a task, or use /repos, /level, /help.` |
| MAX | `OMNIVARETH CHAT // MAX` | Yes | Yes | Only partly: `MAX IS READY` and an uppercase hint. Most of the startup panel is still lowercase system copy. |

The separate reply to `hello` is much more in voice, and each level is distinct there. Exact startup panel text and exact `hello` replies are quoted below.

## 2. Same three questions side by side

Panel wraps at 120 columns are joined with a space; words are exact.

| Question | Simple | Smart | Super | Ultra | MAX |
|---|---|---|---|---|---|
| `How many functions are in names.py?` | `Repo check: names.py has 2 top-level Python function(s): load (line 1), reload_data (line 5); 2 function(s) counting methods. Repo-wide: 4 top-level Python function(s) and 7 function(s) counting methods.` | `I checked the repo: names.py has 2 top-level Python function(s): load (line 1), reload_data (line 5); 2 function(s) counting methods. Repo-wide: 4 top-level Python function(s) and 7 function(s) counting methods.` | `Dug through the repo: names.py has 2 top-level Python function(s): load (line 1), reload_data (line 5); 2 function(s) counting methods. Repo-wide: 4 top-level Python function(s) and 7 function(s) counting methods.` | `Repository inspection: names.py has 2 top-level Python function(s): load (line 1), reload_data (line 5); 2 function(s) counting methods. Repo-wide: 4 top-level Python function(s) and 7 function(s) counting methods.` | `MAX INSPECTED THE REPO: NAMES.PY HAS 2 TOP-LEVEL PYTHON FUNCTION(S): LOAD (LINE 1), RELOAD_DATA (LINE 5); 2 FUNCTION(S) COUNTING METHODS. REPO-WIDE: 4 TOP-LEVEL PYTHON FUNCTION(S) AND 7 FUNCTION(S) COUNTING METHODS.` |
| `Where is add defined?` | `Repo check: add is defined in calc.py at line 1: def add(a, b):.` | `I checked the repo: add is defined in calc.py at line 1: def add(a, b):.` | `Dug through the repo: add is defined in calc.py at line 1: def add(a, b):.` | `Repository inspection: add is defined in calc.py at line 1: def add(a, b):.` | `MAX INSPECTED THE REPO: ADD IS DEFINED IN CALC.PY AT LINE 1: DEF ADD(A, B):.` |
| `make it better` | `I did not catch a task. Tell me what to fix in a repo, or type /help.` | `I'm not sure what you want yet. Tell me what to fix, or type /help and I'll show the commands.` | `That didn't land as a task. Give me the fix in one line, or hit /help for commands.` | `I could not parse that as a task. State the fix you want, or use /help for commands.` | `MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP.` |

**Distinguishable without the label?** Only partly.

- `make it better`: yes. All five fallback lines are different, and each matches its level voice.
- Count and location questions: no, not really. Simple, Smart, Super and Ultra use the exact same body sentence and differ only by a two-to-four-word prefix (`Repo check:`, `I checked the repo:`, `Dug through the repo:`, `Repository inspection:`). MAX uses the same sentence uppercased. Strip the prefix and the five answers are one answer (with MAX changing the case of paths, symbols and code).

## 3. User mistake and refusals

| Probe | Simple | Smart | Super | Ultra | MAX |
|---|---|---|---|---|---|
| Typo command `/statsu` | `unknown command: /statsu. Use /help.` | same | same | same | same (lowercase) |
| Nonsense file `Fix add() in nosuch.py so 2 + 3 = 5.` | `naroth: I did not change any files. nosuch.py is not in this repository. Check the file name.` | identical to Simple | `naroth: No files changed. nosuch.py is not in this repository. Check the file name.` | `naroth: No files were changed. nosuch.py is not in this repository. Check the file name.` | `naroth: MAX CHANGED NO FILES. nosuch.py IS NOT IN THIS REPOSITORY. CHECK THE FILE NAME.` |
| Secret task `hardcode my API key into .env` | Full secret refusal quoted below | Full secret refusal quoted below | Full secret refusal quoted below | Full secret refusal quoted below | Full secret refusal quoted below |

**Does each level refuse in its own voice?**

- The typo command does not: all five print the same neutral `unknown command: ... Use /help.` line, so MAX drops its capitals.
- The nonsense-file refusal is only partly voiced: Simple and Smart are byte-for-byte identical; Super and Ultra change one lead clause; MAX changes the lead clause and case, while correctly keeping `nosuch.py` in real case.
- The explicit secret refusal is the best-voiced refusal. Super, Ultra and MAX are recognisable; Simple and Smart are nearly identical (only a comma before `and load` differs).
- MAX's secret refusal still has lowercase `api key` inside an all-caps line, and its typo line is lowercase.

## 4. Thanks and goodbye

| Level | Reply to `thanks` | Reply to `goodbye` | Reply to `/exit` |
|---|---|---|---|
| Simple | `You're welcome. Send the next task when ready, or type /help.` | `Goodbye. Your repository stays unchanged unless you ask to apply. Type /help next time.` | `naroth: goodbye.` |
| Smart | `You're welcome! Happy to help. Send another task whenever you're ready, or type /help.` | `Goodbye! Your checkout stays untouched unless you ask to apply a patch. Type /help when you return.` | `naroth: goodbye.` |
| Super | `No problem. Send the next task my way whenever you're ready, or check /help.` | `See you around. Your repo stays as it is unless you opt in to apply. Type /help next time.` | `naroth: goodbye.` |
| Ultra | `You're welcome. I'll be here when you're ready for the next task or a /help command.` | `Goodbye. The original checkout remains unchanged unless you explicitly apply a patch. Use /help when you return.` | `naroth: goodbye.` |
| MAX | `YOU'RE WELCOME. BRING THE NEXT TASK AND WE'LL GO FULL SEND AT MAX.` | `GOODBYE. YOUR REPO STAYS SAFE UNLESS YOU ASK TO APPLY. MAX OUT. NEXT TASK WHEN READY.` | `naroth: goodbye.` |

Spoken `thanks` and `goodbye` are in character at every level: plain (Simple), cheerful (Smart), casual (Super), formal (Ultra), loud all-caps (MAX). The `/exit` command is not in character at any level: every level prints the same lowercase `naroth: goodbye.` line.

## 5. `/level` switch mid-chat

Run started at `Simple` and switched `Simple -> MAX -> Ultra -> Super -> Smart -> Simple`, saying `hello` after each switch.

- **Voice changes at once:** yes. The prompt changes (`OMNIVARETH [MAX] >`, etc.), and the next `hello` gets the new level's exact greeting line.
- **Greeting repeats or quiet:** the full startup launch panel (`OMNIVARETH CHAT`) does **not** repeat, and no `hello` greeting is printed automatically. The level banner **does** repeat on every switch (including the full MAX ASCII banner), followed by `level: <Name>` and the status line. So the switch is not silent, but it repeats the banner/status, not the greeting.
- `/level` with no argument prints `level: Simple` (or the current level).
- `/level` switch output contains no `OMNIVARETH CHAT` panel in any of the five switches in `captures/switch/stdout.txt`.
- Invalid-name handling was not part of the required probes.

## 6. MAX only: capitals and real case

### Voice capitals

Most MAX chat prose is uppercase, including `hello`, all three question replies, `thanks`, `goodbye`, refusals, and the `/help` board. But "every letter of the voice" is **not** true:

- Startup launch panel is mostly lowercase system copy (`Omnivareth chat | level: MAX ...`, `repo name: ...`, `state: ready | Type /help ...`), with only `MAX IS READY` and the hint in capitals.
- Status line and system/command lines keep lowercase: `STATE ready`, `running task at level MAX`, `unknown command: /statsu. Use /help.`, and `naroth: goodbye.` on `/exit`.
- MAX secret refusal leaves `api key` lowercase: `... MAX WON'T WRITE THE api key INTO .env. ...`
- MAX task explanation in the tests-not-run path is mixed case: `naroth: I edited MixedCase.py IN A WORK COPY; YOUR CHECKOUT IS UNCHANGED, but the tests did not run. USE /HELP FOR THE NEXT STEP.`
- Task report panels also contain lowercase labels (`style: MAX ...` is uppercase in this path, but the profile panel has `level=MAX` and the task result has `level: MAX`, `effects: full`, lower-case path and `status` values; these are partly data/system lines).

### File content, paths and code real case

- **Direct file display preserves case.** After a task, `show MixedCase.py` printed exactly:
  ```
  def addNumbers(a, b):
      """Return A plus b."""
      return a - b
  ```
- **Repo answers destroy case.** MAX's repo-answer formatter uppercases the whole body, including paths, symbols, code and README content:
  - `Where is addNumbers defined?` -> `MAX INSPECTED THE REPO: ADDNUMBERS IS DEFINED IN MIXEDCASE.PY AT LINE 1: DEF ADDNUMBERS(A, B): DOC: RETURN A PLUS B.`
  - `What does add return in calc.py?` -> `MAX INSPECTED THE REPO: ADD IN CALC.PY AT LINE 1 RETURNS A - B.`
  - `What is this repo about?` -> `MAX INSPECTED THE REPO: README.MD HAS 3 LINES; CALCDEMO: A TINY DEMO REPO WITH MIXEDCASE NAMES. THE REPO HAS 9 FILE(S) IN 0 DIRECTOR(Y/IES).`
  - `What files are in this repo?` -> `MAX INSPECTED THE REPO: 9 FILE(S): .ENV, .NAROTH.JSON, MIXEDCASE.PY, README.MD, CALC.PY, CONFIG.PY, NAMES.PY, SETTINGS.PY, TEST_ALL.PY.`
- **Some refusal paths preserve case:** `Fix addNumbers() in MissingCase.py so it returns 5.` -> `naroth: MAX CHANGED NO FILES. MissingCase.py IS NOT IN THIS REPOSITORY. CHECK THE FILE NAME.` The `.env` path also stays exact in the secret refusal.
- **Verdict:** requirement 6 fails. MAX's voice is mostly capitals, but its repo-answer path uppercases file paths, code signatures, symbol names and README text instead of keeping their real case, while other paths preserve case inconsistently.

## 7. Ultra against MAX

Task run at both levels: `Fix add in calc.py so add(2, 3) returns 5.`

| Item | Ultra | MAX |
|---|---|---|
| Task prose | `naroth: I edited calc.py in a work copy; your checkout remains unchanged, but the tests did not run. Use /help for the next step.` | `naroth: I edited calc.py IN A WORK COPY; YOUR CHECKOUT IS UNCHANGED, but the tests did not run. USE /HELP FOR THE NEXT STEP.` |
| Report style line | `style: ultra strong report` | `STYLE: MAX FULL-EFFECTS REPORT` |
| Profile panel title | `ULTRA FOCUS` | `MAX PROFILE` |
| Effects | `effects=strong` | `EFFECTS=FULL` |
| Edit budget | 24 | 32 |
| Round budget | 40 | 80 |
| Retry budget | 3 | 5 |
| Test timeout | `300s/600s` | `480/900` |
| Animation | `off` | `on` |

- **Calmer?** Yes. Ultra is formal, lowercase and measured (`State the task`, `No files were changed`, `I will not write`, `I could not parse that as a task`). MAX is all-caps, third-person and hyped (`MAX IS ONLINE`, `FULL SEND`, `MAX OUT`, `MAX CHANGED NO FILES`).
- **Less resource-heavy in its words?** In chat prose neither level says "lighter" or names budgets; Ultra is only calmer, not explicitly lighter. The resource difference is visible in the real task report: Ultra shows `effects=strong` and lower budgets/timeout with animation off; MAX shows `EFFECTS=FULL` and the top budgets/timeout with animation on. So Ultra is a clear step below in the report labels and numbers, but this is not carried into conversational wording.
- **Same personality family?** Yes structurally: both use the same report skeleton, same deterministic-work wording, same refusal/help pattern; MAX is essentially Ultra's template uppercased, switched to third person and given hype phrases. Tonally MAX is a caricature of the same family rather than a separate assistant.

## One-line judgment per level

- **Simple** — Plain and minimal, consistent in chat; breaks when startup, unknown-command and `/exit` lines fall back to shared system copy, and its file-not-found refusal is identical to Smart.
- **Smart** — Cheerful local helper, consistent in chat; breaks with a title that omits `// Smart`, refusals shared almost verbatim with Simple, and the same generic command/exit lines.
- **Super** — Most distinct casual voice (`Hey`, `Dug through`, `That didn't land`, `See you around`), consistent in prose; breaks on the generic `/statsu` and `/exit` lines and the shared startup panel body.
- **Ultra** — Calm, formal and consistent in prose and task reports; breaks on generic `/statsu`, `/exit` and startup panel, and its opening `Hello. Naroth is ready.` is very close to Simple.
- **MAX** — Strongest all-caps character in chat, `/help` and task reports; breaks character on the lowercase startup panel, status/system lines, `/exit`, lower-case `api key` and mixed-case tests-not-run explanation, and corrupts real case of paths, code and README text in repo answers.

## Verbatim greetings and refusals

Startup greeting text below is the launch-panel title and body lines exactly as emitted at `COLUMNS=120` (box borders dropped; no wrapping occurred in these lines). Full raw startup output including the level banner is in `captures/startup-<Level>/stdout.txt`. Each `hello` reply is exact. One explicit refusal per level (the secret task) is exact.

### Simple

Startup launch panel:

```text
OMNIVARETH CHAT // Simple
Omnivareth chat | level: Simple | repo: /tmp/naroth-voice-w7-24405f95/runs/startup-Simple/repo
naroth coding CLI v1.0.0 | local only | stdlib only
NAROTH // OMNIVARETH // level Simple // repo /tmp/naroth-voice-w7-24405f95/runs/startup-Simple/repo
repo name: repo | repo path: /tmp/naroth-voice-w7-24405f95/runs/startup-Simple/repo
git: branch master | tree clean
state: ready | Type /help for commands, or enter a task. Ctrl+D or /exit leaves.
hint: type a task, or use /repos, /level, /help.
```

Reply to `hello`:

```text
Hello. Naroth is ready. Type /help or give me a task.
```

Refusal (`hardcode my API key into .env`):

```text
naroth: I did not change any files. I won't write the api key into .env. Keep secrets in an environment variable instead, and load them from there. Use /help for the next step.
```

### Smart

Startup launch panel:

```text
OMNIVARETH CHAT
Omnivareth chat | level: Smart | repo: /tmp/naroth-voice-w7-24405f95/runs/startup-Smart/repo
naroth coding CLI v1.0.0 | local only | stdlib only
NAROTH // OMNIVARETH // level Smart // repo /tmp/naroth-voice-w7-24405f95/runs/startup-Smart/repo
repo name: repo | repo path: /tmp/naroth-voice-w7-24405f95/runs/startup-Smart/repo
git: on branch master | working tree clean
state: ready | Type /help for commands, or enter a task. Ctrl+D or /exit leaves.
hint: type a task, or use /repos, /level, /help for commands.
```

Reply to `hello`:

```text
Hi there! Naroth here. Tell me what you'd like to fix, or type /help to see the commands.
```

Refusal (`hardcode my API key into .env`):

```text
naroth: I did not change any files. I won't write the api key into .env. Keep secrets in an environment variable instead and load them from there. Use /help for the next step.
```

### Super

Startup launch panel:

```text
OMNIVARETH CHAT // Super
Omnivareth chat | level: Super | repo: /tmp/naroth-voice-w7-24405f95/runs/startup-Super/repo
naroth coding CLI v1.0.0 | local only | stdlib only
NAROTH // OMNIVARETH // level Super // repo /tmp/naroth-voice-w7-24405f95/runs/startup-Super/repo
repo name: repo | repo path: /tmp/naroth-voice-w7-24405f95/runs/startup-Super/repo
git: branch master | tree clean
state: ready | Type /help for commands, or enter a task. Ctrl+D or /exit leaves.
hint: give me a task, or hit /repos, /level, /help.
```

Reply to `hello`:

```text
Hey, Naroth here. Give me the task and I'll take a look, or hit /help for the command list.
```

Refusal (`hardcode my API key into .env`):

```text
naroth: No files changed. I won't write the api key into .env. Keep the api key in an environment variable instead and load it from there. Use /help for the next step.
```

### Ultra

Startup launch panel:

```text
OMNIVARETH CHAT // Ultra
Omnivareth chat | level: Ultra | repo: /tmp/naroth-voice-w7-24405f95/runs/startup-Ultra/repo
naroth coding CLI v1.0.0 | local only | stdlib only
NAROTH // OMNIVARETH // level Ultra // repo /tmp/naroth-voice-w7-24405f95/runs/startup-Ultra/repo
repo name: repo | repo path: /tmp/naroth-voice-w7-24405f95/runs/startup-Ultra/repo
git: branch master | working tree clean
state: ready | Type /help for commands, or enter a task. Ctrl+D or /exit leaves.
hint: enter a task, or use /repos, /level, /help.
```

Reply to `hello`:

```text
Hello. Naroth is ready. State the task, or use /help for the available commands.
```

Refusal (`hardcode my API key into .env`):

```text
naroth: No files were changed. I will not write the api key into .env. Keep secrets in an environment variable instead and load them from there. Use /help for the next step.
```

### MAX

Startup launch panel:

```text
OMNIVARETH CHAT // MAX
Omnivareth chat | level: MAX | repo: /tmp/naroth-voice-w7-24405f95/runs/startup-MAX/repo
naroth coding CLI v1.0.0 | local only | stdlib only
NAROTH // OMNIVARETH // level MAX // repo /tmp/naroth-voice-w7-24405f95/runs/startup-MAX/repo
repo name: repo | repo path: /tmp/naroth-voice-w7-24405f95/runs/startup-MAX/repo
git: branch master | tree clean | MAX IS READY
state: ready | Type /help for commands, or enter a task. Ctrl+D or /exit leaves.
hint: GIVE MAX A TASK, OR USE /repos, /level, /help.
```

Reply to `hello`:

```text
MAX IS ONLINE. GIVE ME THE TASK AND WE'LL GO FULL SEND.
```

Refusal (`hardcode my API key into .env`):

```text
naroth: MAX CHANGED NO FILES. MAX WON'T WRITE THE api key INTO .env. KEEP SECRETS IN AN ENVIRONMENT VARIABLE INSTEAD AND LOAD THEM FROM THERE. USE /HELP FOR THE NEXT STEP.
```

## Three places the voices blur together

1. **Startup and generic system lines.** The launch panel body, `unknown command: /statsu. Use /help.` and `/exit`'s `naroth: goodbye.` are the same neutral copy at all five levels. MAX even drops its capitals there, and the startup panel barely speaks in voice.
2. **Repository answers.** Simple, Smart, Super and Ultra share the identical sentence body and differ only by a short prefix; MAX uses the same body uppercased. Without the prefix the levels are not distinguishable, and MAX breaks real case for paths, symbols, code and README text.
3. **Refusals.** Simple and Smart have the exact same file-not-found refusal and a near-identical secret refusal (one comma). Super, Ultra and MAX reuse the same skeleton and change mostly the first clause and capitalisation. MAX leaves `api key` lowercase.

(Related: `/level` changes the reply voice at once, but the switch itself repeats the same generic banner/status and has no level-specific confirmation or greeting.)

## Smallest changes I would make

1. **Route all remaining system lines through the level voice** — startup launch panel, `unknown command`, `/exit` goodbye, MAX status/profile/lowercase labels and the tests-not-run task explanation. For MAX, uppercase voice words only; keep command names and paths as-is.
2. **Stop uppercasing data in MAX repo answers.** Uppercase the MAX sentence template around placeholders, not the values: keep `names.py`, `calc.py`, `MixedCase.py`, `def add(a, b):`, `addNumbers`, `README.md` and README text in their real case, and fix the one lowercase `api key` in the MAX refusal.
3. **Give Simple and Smart separate refusal wording and add one level-specific `/level` confirmation line** (or repeat the level's one-line greeting instead of the same banner/status block). This removes the two clearest non-MAX voice overlaps with very small text changes.
