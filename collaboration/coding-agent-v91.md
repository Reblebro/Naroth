# Seth Code v91
Seth now has a local model-driven repository coding loop, independent of his original experimental weights. The default backend is the owner's local Ollama qwen3.5:9b-codex-32k alias. The backend is explicitly labeled in the report; it is not native Seth intelligence.

From the repository root:
```bash
python3 naroth/seth_code91.py --repo "/path/to/project" --goal "Find and fix the controller mapping bugs" --out "$HOME/seth-code-result"
```
For an optional owner-approved test, add `--test 'python3 -m unittest'` (repeatable). Test execution requires Linux bubblewrap and working user namespaces. There is no unsandboxed fallback; sandbox excludes home, credentials, external network and GPU devices. Builds requiring system-specific paths/dependencies may fail or be unavailable. The model cannot supply commands, only select approved test indices. The original checkout is never edited. Only committed HEAD is copied; dirty/untracked source is excluded. Review the resulting changes.patch and report.json. A reported finish is not proof of task correctness; only owner-approved tests that passed on the final patch are labeled passed. No push or automatic apply.
The agent tests use a deterministic simulated model to exercise the entire edit loop and Git patch validity. They do not establish actual Qwen coding performance. Real model inference requires a running local Ollama and the specified model. No local installation or inference on the owner's hardware is performed by this commit.
