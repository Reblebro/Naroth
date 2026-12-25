# Run the prototype harness

Work from the directory that contains `naroth-discovery-pack.zip`.

Unpack:

```
unzip -q naroth-discovery-pack.zip -d naroth-discovery-pack
```

Working directory:

```
cd naroth-discovery-pack/e3c8c7e82
```

Run:

```
PYTHONPATH=naroth python3 -B collaboration/run_discovery_prototype.py
```

## Expected output shape

The command prints one JSON object with these top-level keys:

```json
{
  "prompt": "One test fails. Fix the code.",
  "combined": {"accepted": 13, "total": 13, "fixed": 10, "refused": 3, "failed": 0},
  "original": {"accepted": 8, "total": 8, "fixed": 7, "refused": 1, "failed": 0},
  "new": {"accepted": 5, "total": 5, "fixed": 3, "refused": 2, "failed": 0},
  "results": [],
  "no_defects": {}
}
```

- `combined`: 13 accepted of 13, 10 fixed, 3 refused, 0 failed.
- `original`: 8 accepted of 8, 7 fixed, 1 refused, 0 failed.
- `new`: 5 accepted of 5, 3 fixed, 2 refused, 0 failed.
- `results`: one entry for each of the 13 scored fixtures.
- `no_defects`: results for `all_good` and `all_good_pytest`. Each must have
  `status` `"no_defect"`, `changed_files` `[]`, `diff` `""`, baseline
  `"passed"`, and planner summary
  `configured tests passed; no failing test to discover a target from`.

`fixed` means `status` is `"passed"`. `refused` means `status` is `"refused"`.
`accepted` counts both. `failed` counts any other outcome.
