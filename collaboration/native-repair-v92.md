# Seth native repair v92
No Ollama, Qwen, external model or API. Train an original small neural ranking network from scratch on local CPU. Candidate enumeration and behavioral features are engineered; independent AST interpretation verifies the neural selection against search and separate validation cases. Limited to standalone pure integer Python expressions with one operator fault, not arbitrary project repair or Codex equivalence. Held-out ranges and names test transfer; identifiable synthetic cases intentionally exclude ambiguous repairs. No project files are changed, and no generated code is executed. The demo is a deliberately broken fixture, not a real !Scale bug.
```bash
python3 naroth/native_repair92.py train --steps 250 --threads 2 --out "$HOME/seth-native-repair92"
python3 naroth/native_repair92.py demo --model "$HOME/seth-native-repair92" --out "$HOME/seth-native-demo92"
```
A local PyTorch installation is required. A failed gate leaves the candidate separate and prevents demo activation. Real repair mode accepts a standalone source and a JSON object with search and validation arrays of [[x,y], expected] pairs. The user reviews the output patch; no live source edits.
