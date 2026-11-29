# v0.55 Coding workshop

Separate native normalized-reference specialist derived from v0.54, 700 supervised updates (12,150 to 12,850), 266,400 parameters. The normalization layer maps positional names to temporary canonical names before inference and restores the target identifiers afterward. No expected answer is supplied at inference. There are 527 distinct normalized training records.

| Evaluation group | v0.54 raw | v0.55 routed |
|---|---:|---:|
| Expanded familiar expressions | 6/108 | 108/108 |
| Templates withheld from this trial | 0/64 | 8/64 |
| Legacy composition | 11/64 | 64/64 |
| Legacy reference | 63/64 | 64/64 |
| Plain completion (unchanged v0.54 model) | 32/38 | 32/38 |
| Aggregate | 112/338 | 276/338 |

Familiar normalized inputs may coincide with training examples. Withheld patterns are absent from this trial generator; earlier training exposure is not excluded. Only one of eight withheld templates was successfully transferred in all identifier variants. The existing deterministic reference adapter separately scored 300/300 on supplied reference-pair tasks, not independent code generation. These are AST comparisons, not behavioral tests or general intelligence measurements.

Eight normalization and reference-adapter tests passed. Original v0.54 checkpoint remains in the downloadable standalone workshop package. New candidate SHA-256: 277f9668d96ea83bde5788f315aa1b93455600a1c51264ae9b9b30168a5685e5.

Package: Seth-Native-v0.55-Coding-Workshop.zip. SHA-256: 0663012657dc2f79814dacc9ea24b53007d9a6d968be4f6e43e24f0258fdd021. The separately delivered archive contains actual model weights, trial source, evaluation records, launcher and focused tests. No automatic deployment or code execution. This commit records the experiment; it does not publish a GitHub Release or binary asset.
