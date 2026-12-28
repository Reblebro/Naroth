# Proof check: null result at 5ce927b1 vs 1599ecbe

## 1. The trees differ

| File | sha256 at 1599ecbe | sha256 at 5ce927b1 | Changed |
|---|---|---|---|
| naroth/naroth_cli/native_planner.py | de0e8e50fdc7c7fbf192b1cd0fdf16d4ed1abe145eda4d42faeb5dbfb5c4de0b | a7d107e2e6323783b95b4940274b76026d5044e56ff91c6e0e6fedaef5e22110 | yes |
| naroth/naroth_cli/discovery_context.py | fcdef875c1a68557f856ccd5e727a39b9621534870ba8fe3a8082e997c092de7 | 294036eb5e4caed4afca863b0988e625b0bfbc5f793b343b4ecc6541f67d29c1 | yes |

Changed lines in naroth/naroth_cli/ between 1599ecbebcd61f8afb51aad4bbcff216d5f6a893 and 5ce927b1efbd379518b0e5779e350d3a94408f65:

- 7 files changed, 1204 insertions(+), 206 deletions(-), 1410 changed lines in total.

| File | Added | Removed |
|---|---|---|
| naroth/naroth_cli/core.py | 2 | 0 |
| naroth/naroth_cli/discovery_context.py | 336 | 12 |
| naroth/naroth_cli/gap_discovery.py | 26 | 1 |
| naroth/naroth_cli/native_planner.py | 335 | 61 |
| naroth/naroth_cli/runner.py | 40 | 0 |
| naroth/naroth_cli/selfdev.py | 1 | 1 |
| naroth/naroth_cli/selfdev_receipt.py | 464 | 131 |

The 7 changed files are the only changed files in naroth/naroth_cli/.

## 2. Rows only reach code that did not change

All 40 prompts are repository questions or slash commands (/status, /resume, /clear, /repos, /repo). None is a change task. So no row calls core.run_task or native_planner._plan_impl. The slash commands are in chat.py and session_resume.py, which did not change.

These files did not change at all between the two heads (same sha256 at both heads):

| File | sha256 at both heads |
|---|---|
| naroth/naroth_cli/repo_answers.py | 0e0189042c17fd9d63ac68f98aa973174803c8062e8205c10ffbd9d7d8b59cd1 |
| naroth/naroth_cli/repo_format.py | f1a2dad33d06367c7cb103af7c1c69a2be19bdc5820040609888d1d39bedaf5a |
| naroth/naroth_cli/talk.py | 023a05435b87048a95d9bc171dfae2fc748c8ca421846aea39a5290b3f25ef63 |
| naroth/naroth_cli/voice.py | 158aa4fe76bd963ae5337178450b6c941ec1fc9b6b23f2e11900945e50fade2e |
| naroth/naroth_cli/repo_scan.py | 5fa449a2c1c804a2b294c1d911e21d4c840246be9c2c3f33a1fecfbafd33acea |
| naroth/naroth_cli/chat.py | b8687cf9acbab642348a186d12aab17b6a5ca1d4dd75beb757cd32c897ae3699 |

Open row handlers (all in unchanged files):

| Row | Handler function and location | Changed between heads? |
|---|---|---|
| SW1 | repo_answers.is_repo_question (route) then repo_answers.answer_question clarify path at repo_answers.py:1686, via repo_format._clarification_reply | No |
| SW2 | repo_answers.is_repo_question (route) then repo_answers.answer_question clarify path at repo_answers.py:1686, via repo_format._clarification_reply | No |
| SW3 | repo_answers.answer_question at repo_answers.py:1956-1964, via repo_format._asked_symbol_name | No |
| SW4 | repo_answers.is_repo_question (route) then repo_answers.answer_question clarify path at repo_answers.py:1686, via repo_format._clarification_reply | No |
| KK1 | repo_answers.answer_question then repo_format._symbol_answer at repo_format.py:518 | No |
| KK2 | repo_answers.answer_question then repo_format._symbol_answer at repo_format.py:518 | No |
| CA1 | repo_answers.is_repo_question returns False at repo_answers.py:1229/1253, then talk.route_chat to voice.reply at voice.py:814-816 | No |
| CA2 | repo_answers.is_repo_question returns False at repo_answers.py:1225/1253, then talk.route_chat to voice.reply at voice.py:814-816 | No |
| CA3 | repo_answers.is_repo_question returns False at repo_answers.py:1232, then talk.route_chat to voice.general_question_reply at voice.py:819-822 | No |
| CA4 | repo_answers.is_repo_question returns False at repo_answers.py:1241/1253, then talk.route_chat to voice.general_question_reply at voice.py:819-822 | No |
| CA5 | repo_answers.is_repo_question returns False at repo_answers.py:1195/1253, then talk.route_chat to voice.general_question_reply at voice.py:819-822 | No |

native_planner.py and discovery_context.py changed, but no open row reaches them. discovery_context is imported only by gap_discovery, and gap_discovery is reached from core.run_task. Rows do not call run_task.

## 3. Build id from the CLI output

The CLI prints only a version string at startup. It prints no head, commit, or build id.

- Startup lines in both runs: `local coding CLI v1.0.0` and `naroth coding CLI v1.0.0 | local only | stdlib only`.
- I searched all 80 session outputs at each head for build, commit, revision, version, or head text. No build id appears.
- Rows checked: AD1 (pass), N1 (pass), SW1 (fail). Simple and MAX give the same startup lines at both heads.

## 4. Verdict

Real null result. It is not a measurement fault.

The two trees differ: the two named files have different hashes, and naroth/naroth_cli/ has 1410 changed lines in 7 files. But every handler on the path of all 40 rows is in a file that is byte-identical at the two heads. Honestly, the CLI does not print its build id, so the saved output alone cannot show which head it ran. The proof rests on the read-only git archive of the recorded commit and the identical handler file hashes.
