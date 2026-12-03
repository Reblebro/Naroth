# v0.59 Neural refinement (Seth.Main)

Two isolated refinements of v0.58: 450 expression updates and 350 body updates, 304 and 108 distinct normalized training records respectively. Each checkpoint retains 266,400 parameters and 192-byte context. The unified local interface routes simple specification prompts to the appropriate specialist, reference pairs to structural transfer, plain completion to the preserved v0.54 checkpoint. Identifier restoration and compilation-only checks reject unsupported generated syntax; no code execution or automatic promotion.

| Same prompts | v0.58 | v0.59 |
|---|---:|---:|
| Previously difficult expression wording (rehearsed) | 11/79 | 79/79 |
| Previously withheld expression combinations (rehearsed) | 0/24 | 24/24 |
| Prior specification groups (rehearsed) | 235/266 | 266/266 |
| Familiar body tasks (rehearsed) | 36/45 | 45/45 |
| Prior withheld body wording and patterns (rehearsed) | 0/59 | 59/59 |
| Fresh expression wording | 0/44 | 13/44 |
| Fresh expression combinations | 0/24 | 0/24 |
| Fresh body wording and patterns | 0/39 | 0/39 |
| Total | 282/580 | 486/580 |

Rehearsed cases were deliberately used for training after normalization. Fresh groups were withheld from this trial; identifier variants can share canonical inputs, and earlier exposure is not excluded. AST exact match is not behavioral correctness. Broad intelligence and Codex parity are unmeasured. Older checkpoints preserved. 18 focused tests passed; inference demonstration, ZIP integrity and checkpoint hashes verified.

Expression candidate SHA-256: e0b33d8ac323e4f27782f2cc78800f822c530475ec22b1ee60bf48b0e90daee4
Body candidate SHA-256: 32fdf117b2d170530e2d61e569418f717828173cd3261dcc5675f05d77b44fc0

Separate downloadable archive: Seth-Native-v0.59-Neural-Refinement.zip
SHA-256: d96d325f400e9e62ceb3c29a4e46991a789d6a81ed609da4d86b7a20a1a2448f

This commit records the experiment, not a binary release or installation. The update channel and website remain unchanged.
