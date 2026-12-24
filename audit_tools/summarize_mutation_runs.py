#!/usr/bin/env python3
"""Aggregate per-batch mutation-run logs into one summary and verify integrity."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from run_mutation_rows import load_rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, type=Path)
    parser.add_argument("--logs", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    base = args.base.resolve()
    logs = args.logs.resolve()
    record_rows = load_rows(base)
    record_ids = {row["id"] for row in record_rows}
    rows = []
    for path in sorted(logs.glob("batch_*.jsonl")):
        if "partial" in path.name:
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    row_ids = {row["row_id"] for row in rows}
    totals = {
        "batches": len(sorted(p for p in logs.glob("batch_*.jsonl") if "partial" not in p.name)),
        "rows_run": len(rows),
        "unique_row_ids": len(row_ids),
        "caught": sum(1 for row in rows if row["caught"]),
        "survived": sum(1 for row in rows if row["survived"]),
        "errored": sum(1 for row in rows if row["errored"]),
        "restored": sum(1 for row in rows if row["restored"]),
        "test_real": sum(1 for row in rows if row["test_real"]),
        "old_unique": sum(1 for row in rows if row["old_unique"]),
        "mutated_parses": sum(1 for row in rows if row["mutated_parses"]),
        "missing_from_record": sorted(record_ids - row_ids),
        "extra_not_in_record": sorted(row_ids - record_ids),
    }
    survivors = [row for row in rows if row["survived"]]
    errors = [row for row in rows if row["errored"]]
    lines = []
    lines.append("# Mutation-row run summary")
    lines.append("")
    lines.append(f"Base commit: `74e4f9e16bd55f3168d1d4b7423216c888ebdee1`")
    lines.append("")
    lines.append("| Metric | Count |")
    lines.append("| --- | ---: |")
    for key in ("batches", "rows_run", "unique_row_ids", "caught", "survived",
                "errored", "restored", "test_real", "old_unique", "mutated_parses"):
        lines.append(f"| {key} | {totals[key]} |")
    lines.append("")
    lines.append(f"Missing from run: {totals['missing_from_record'] or 'none'}")
    lines.append(f"Extra not in record: {totals['extra_not_in_record'] or 'none'}")
    lines.append("")
    lines.append("## Per-batch counts")
    lines.append("")
    lines.append("| Batch | Rows | Caught | Survived | Errored | Restored | Base clean |")
    lines.append("| ---: | ---: | ---: | ---: | ---: | ---: | --- |")
    for batch in range(1, totals["batches"] + 1):
        batch_rows = [row for row in rows if row.get("batch") == batch]
        summary_path = logs / f"batch_{batch:04d}_summary.txt"
        base_clean = "unknown"
        if summary_path.exists():
            first = summary_path.read_text(encoding="utf-8").splitlines()[0]
            if "base_clean=True/True" in first:
                base_clean = "yes"
            elif "base_clean=" in first:
                base_clean = first.split("base_clean=", 1)[1].strip()
        lines.append(
            f"| {batch} | {len(batch_rows)} | {sum(r['caught'] for r in batch_rows)} | "
            f"{sum(r['survived'] for r in batch_rows)} | {sum(r['errored'] for r in batch_rows)} | "
            f"{sum(r['restored'] for r in batch_rows)} | {base_clean} |"
        )
    lines.append("")
    lines.append(f"## Survivors ({len(survivors)})")
    lines.append("")
    for row in survivors:
        lines.append(f"- `{row['row_id']}` — `{row['file']}` — `{row['test_method']}` — outcome `{row['outcome']}`, rc `{row['returncode']}`")
    lines.append("")
    lines.append(f"## Errors ({len(errors)})")
    lines.append("")
    for row in errors:
        detail = str(row.get("detail", "")).replace("\n", " ").strip()
        lines.append(f"- `{row['row_id']}` — `{row['file']}` — `{row['test_method']}` — outcome `{row['outcome']}`, rc `{row['returncode']}`, restored `{row['restored']}` — {detail}")
    lines.append("")
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(totals, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
