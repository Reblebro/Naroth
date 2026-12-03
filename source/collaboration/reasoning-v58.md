# v0.58 Multi-statement workshop (Seth.Main)

Two isolated native-model experiments derived from the v0.56 specification specialist (13,450 checkpoint updates). Each specialist has 266,400 parameters and a 192-byte context. The v0.54, v0.55 and v0.56 checkpoints are preserved.

Expression trial: 300 supervised updates, 1,388 distinct training records.
Body trial: 400 supervised updates, 339 distinct training records.

| Identical evaluation prompts | v0.56 | v0.58 candidate |
|---|---:|---:|
| Prior familiar specifications | 111/116 | 106/116 |
| Prior paraphrases, rehearsed in this run | 5/110 | 97/110 |
| Prior combinations, rehearsed in this run | 0/40 | 32/40 |
| Newly withheld wording | 16/79 | 11/79 |
| Newly withheld combinations | 0/24 | 0/24 |
| Multi-statement bodies, familiar wording and disjoint variable names | 0/45 | 36/45 |
| Multi-statement withheld wording | 0/41 | 0/41 |
| Withheld body patterns | 0/18 | 0/18 |

The expression candidate regresses on newly withheld wording and is not promoted. The multi-statement specialist learns familiar loop and branch patterns but fails withheld patterns. Earlier exposure to withheld material is not excluded. AST exact match is not behavioral verification or general intelligence. No generated code was executed.

10 focused tests passed; both specialist inference demonstrations, checkpoint hashes and ZIP integrity were verified.

Expression checkpoint SHA-256: 7936572f2978b7c45fe73d3ef98149dfaf5a8f423b441f80fa1153c5dc9ff0dd
Body checkpoint SHA-256: 1eb29ca53d6d1f79b982cab72ac2a851cc66eec7558be4209335edc1f8221f7b

Separate downloadable package: Seth-Native-v0.58-Multistatement-Workshop.zip
SHA-256: cb142ec263de3eaf9afb4b12f6deb6724b3902b3517fe4a0803cfacd880d016d

This source commit documents the experiments. It does not contain binary weights, publish a GitHub Release or activate a new installed version. The update channel remains unchanged; the existing automatic updater cannot retrieve the separately delivered ZIP. Website unchanged. Codex was not evaluated.
