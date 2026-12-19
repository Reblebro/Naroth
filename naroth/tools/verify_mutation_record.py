#!/usr/bin/env python3
"""Verify the mutation record without running any mutants.

The checker reads the mutation record and checks:
- each mutation row is one physical line;
- each mutation ID is unique;
- every recorded old span matches current source exactly once;
- running totals match the listed module rows and mutation rows;
- every Python module in the running sweep list has mutation rows;
- the record states the remaining unswept production Python list.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RECORD = ROOT / "docs" / "suite-doctor-mutation-record.md"

STATUS_RE = re.compile(r"^(?:KILLED|SURVIVED|EQUIVALENT|TIMEOUT)\b")
RUNNING_HEADING_RE = re.compile(
    r"^### Running list of modules swept \(rounds (\d+)-(\d+)\)"
)
TOTALS_RE = re.compile(
    r"^Running totals across rounds (\d+)-(\d+): "
    r"\*\*(\d+) distinct modules, (\d+) mutants\*\*"
)
LIST_ROW_RE = re.compile(r"^\| `([^`]+)` \| ([^|]+?) \| (\d+) \|$")
MODULE_CELL_RE = re.compile(r"^`([^`]+?):(\d+)`$")
MUTATION_RE = re.compile(r"^`(.*?)`\s*->\s*(.*)$", re.S)
ID_RE = re.compile(r"^R\d+-")
BREAKDOWN_RE = re.compile(r"round (\d+): (\d+)")
UNSWEPT_RE = re.compile(
    r"Remaining\s+unswept\s+Naroth\s+production\s+Python\s+files:\s*(.+)"
)


def split_cells(line):
    """Split one markdown table row, keeping backslash escapes intact."""
    stripped = line.strip()
    if len(stripped) < 2 or not stripped.startswith("|") or not stripped.endswith("|"):
        return None
    cells = []
    current = []
    escaped = False
    for ch in stripped[1:-1]:
        if escaped:
            current.append("\\")
            current.append(ch)
            escaped = False
        elif ch == "\\":
            escaped = True
        elif ch == "|":
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
    if escaped:
        return None
    cells.append("".join(current).strip())
    return cells


def decode_span(raw, translate_newlines):
    """Decode markdown backslash escapes in a recorded old span."""
    out = []
    i = 0
    while i < len(raw):
        ch = raw[i]
        if ch == "\\" and i + 1 < len(raw):
            nxt = raw[i + 1]
            if nxt == "\\":
                out.append("\\")
                i += 2
                continue
            if nxt == "|":
                out.append("|")
                i += 2
                continue
            if nxt == "n" and translate_newlines:
                out.append("\n")
                i += 2
                continue
            out.append("\\")
            out.append(nxt)
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def resolve_source(module, root):
    """Resolve a recorded module name to its current source file."""
    workspace = root.parent
    if module.startswith(("naroth/", "ios-companion/")):
        return workspace / module
    if module.endswith(".py"):
        return root / module
    workspace_candidate = workspace / module
    return workspace_candidate if workspace_candidate.exists() else root / module


def normalize_module(module):
    """Normalize the naroth/ prefix used by some Python module rows."""
    if module.startswith("naroth/") and module.endswith(".py"):
        return module[len("naroth/"):]
    return module


def parse_mutation_rows(lines, problems):
    """Parse one-line mutation result rows and check IDs and structure."""
    rows = []
    first_line_for_id = {}
    for lineno, line in enumerate(lines, 1):
        if not line.startswith("| R"):
            continue
        cells = split_cells(line)
        if cells is None:
            problems.append(
                f"line {lineno}: split row: mutation row must be one physical line "
                "starting and ending with '|'"
            )
            continue
        if len(cells) not in (4, 5):
            problems.append(
                f"line {lineno}: split row: mutation row must be one physical line "
                f"with 4 or 5 cells, got {len(cells)}"
            )
            continue
        if not STATUS_RE.match(cells[-1]):
            # Reinforcement note rows repeat a mutation ID and end with prose.
            continue
        row_id = cells[0]
        module_match = MODULE_CELL_RE.match(cells[1])
        mutation_match = MUTATION_RE.match(cells[2])
        if not ID_RE.match(row_id) or not module_match or not mutation_match:
            problems.append(
                f"line {lineno}: malformed mutation row {row_id}: expected a "
                "round ID, `module:line`, and `old` -> `new`"
            )
            continue
        if row_id in first_line_for_id:
            problems.append(
                f"line {lineno}: duplicate mutation ID {row_id} "
                f"(first used at line {first_line_for_id[row_id]})"
            )
        else:
            first_line_for_id[row_id] = lineno
        rows.append(
            {
                "line": lineno,
                "id": row_id,
                "module": module_match.group(1),
                "source_line": int(module_match.group(2)),
                "old_raw": mutation_match.group(1),
                "result": cells[-1],
            }
        )
    return rows


def check_spans(rows, root, problems):
    """Check that each recorded old span matches current source exactly once."""
    source_cache = {}
    for row in rows:
        module = row["module"]
        source = resolve_source(module, root)
        if not source.is_file():
            problems.append(
                f"line {row['line']} ({row['id']}): source file missing: {module}"
            )
            continue
        if source not in source_cache:
            source_cache[source] = source.read_text()
        source_text = source_cache[source]
        counts = [
            source_text.count(decode_span(row["old_raw"], translate_newlines=True)),
            source_text.count(decode_span(row["old_raw"], translate_newlines=False)),
        ]
        if 1 not in counts:
            problems.append(
                f"line {row['line']} ({row['id']}): stale old span in {module}: "
                f"expected exactly 1 source match, found {max(counts)} "
                f"(raw match counts {counts})"
            )


def check_running_totals(lines, rows, problems):
    """Check the running list table, declared totals, and mutation rows."""
    heading_index = None
    heading_range = None
    for index, line in enumerate(lines):
        match = RUNNING_HEADING_RE.match(line)
        if match:
            heading_index = index
            heading_range = (int(match.group(1)), int(match.group(2)))
            break
    if heading_index is None:
        problems.append(
            "record is missing the '### Running list of modules swept "
            "(rounds 12-34)' section"
        )
        return None
    totals_index = None
    totals_match = None
    for index in range(heading_index + 1, len(lines)):
        match = TOTALS_RE.match(lines[index])
        if match:
            totals_index = index
            totals_match = match
            break
    if totals_index is None:
        problems.append(
            "record is missing the 'Running totals across rounds ...' totals line"
        )
        return None
    totals_range = (int(totals_match.group(1)), int(totals_match.group(2)))
    declared_modules = int(totals_match.group(3))
    declared_mutants = int(totals_match.group(4))
    if heading_range != totals_range:
        problems.append(
            f"running total mismatch: running list heading rounds "
            f"{heading_range[0]}-{heading_range[1]} does not match totals rounds "
            f"{totals_range[0]}-{totals_range[1]}"
        )
    listed_rows = []
    for line in lines[heading_index + 1:totals_index]:
        match = LIST_ROW_RE.match(line)
        if match:
            listed_rows.append(
                (match.group(1), match.group(2).strip(), int(match.group(3)))
            )
    table_modules = len(listed_rows)
    table_mutants = sum(row[2] for row in listed_rows)
    if table_modules != declared_modules:
        problems.append(
            f"running total mismatch: declared {declared_modules} distinct modules "
            f"but running list has {table_modules} rows"
        )
    if table_mutants != declared_mutants:
        problems.append(
            f"running total mismatch: declared {declared_mutants} mutants "
            f"but running list rows sum to {table_mutants}"
        )
    breakdown = {}
    if totals_index + 1 < len(lines):
        breakdown = {
            int(round_number): int(count)
            for round_number, count in BREAKDOWN_RE.findall(
                lines[totals_index + 1]
            )
        }
    if breakdown:
        breakdown_total = sum(breakdown.values())
        if breakdown_total != declared_mutants:
            problems.append(
                f"running total mismatch: round breakdown sums to "
                f"{breakdown_total} but declared mutants is {declared_mutants}"
            )
        listed_rounds = set()
        for _, rounds_text, _ in listed_rows:
            listed_rounds.update(
                int(token) for token in re.findall(r"\d+", rounds_text)
            )
        if set(breakdown) != listed_rounds:
            problems.append(
                f"running total mismatch: breakdown rounds {sorted(breakdown)} "
                f"do not match running list rounds {sorted(listed_rounds)}"
            )
    start_round, end_round = totals_range
    actual_round_counts = Counter()
    actual_module_counts = Counter()
    for row in rows:
        round_number = int(row["id"].split("-", 1)[0][1:])
        if start_round <= round_number <= end_round:
            actual_round_counts[round_number] += 1
            actual_module_counts[normalize_module(row["module"])] += 1
    if breakdown:
        for round_number in sorted(set(breakdown) | set(actual_round_counts)):
            listed = breakdown.get(round_number, 0)
            actual = actual_round_counts.get(round_number, 0)
            if listed != actual:
                problems.append(
                    f"running total mismatch: round {round_number} lists {listed} "
                    f"mutants but has {actual} mutation rows"
                )
    listed_module_counts = Counter()
    for module, _, mutants in listed_rows:
        listed_module_counts[normalize_module(module)] += mutants
    for module in sorted(set(listed_module_counts) | set(actual_module_counts)):
        listed = listed_module_counts.get(module, 0)
        actual = actual_module_counts.get(module, 0)
        if listed != actual:
            if module.endswith(".py") and actual == 0:
                problems.append(
                    f"production Python module in sweep list has no mutation rows: "
                    f"{module} (lists {listed} mutants)"
                )
            else:
                problems.append(
                    f"running total mismatch: module {module} lists {listed} "
                    f"mutants in the running list but has {actual} mutation rows"
                )
    unswept_match = None
    for match in UNSWEPT_RE.finditer("\n".join(lines)):
        unswept_match = match
    if not unswept_match:
        problems.append(
            "record does not state the remaining unswept production Python files list"
        )
        return None
    value = unswept_match.group(1).strip()
    first = value.replace("*", "").replace("`", "").split(".")[0].strip()
    unswept = "none" if first.lower() in ("none", "0") else first
    return {
        "modules": declared_modules,
        "mutants": declared_mutants,
        "unswept": unswept,
    }


def check_record(record_path, root):
    """Verify the record and return an exit code with output on stdout."""
    record_path = Path(record_path)
    root = Path(root)
    try:
        text = record_path.read_text()
    except OSError as exc:
        print(f"FAIL: cannot read record {record_path}: {exc}")
        return 1
    lines = text.splitlines()
    problems = []
    rows = parse_mutation_rows(lines, problems)
    check_spans(rows, root, problems)
    summary = check_running_totals(lines, rows, problems)
    if problems:
        print(f"FAIL: {len(problems)} problem(s) in {record_path}")
        for problem in problems:
            print(f"- {problem}")
        return 1
    print(
        f"OK: verified {len(rows)} mutation rows, {summary['modules']} modules, "
        f"{summary['mutants']} mutants, unswept production Python files: "
        f"{summary['unswept']}"
    )
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, default=DEFAULT_RECORD)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    return check_record(args.record, args.root)


if __name__ == "__main__":
    raise SystemExit(main())
