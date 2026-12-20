#!/usr/bin/env python3
"""Holdout for Worker 9 mutation-record fix and validator attacks.

Run from the audit workspace:

    python3 -B audit_holdouts/selfdev_mutation_record_fix_holdout.py --checkout <path>

It checks that all 17 formerly broken targeted-test cells name existing test
methods, then attacks collaboration/validate_mutations.py with three bad
record copies: a made-up method, a duplicate row id, and an old snippet that
does not appear exactly once. Each bad record must fail and must report the
affected row id.
"""
from __future__ import annotations

import argparse
import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TARGETS = (
    "CB-structure-return-control", "CB-structure-return-parent",
    "CB-eval-no-cases", "CB-edit-symbol",
    "Q-request-discovery-guard", "B-edit-newseg", "CS-request-discovery-gate",
    "DG-request-discovery-gate", "MN-gate-off", "BO-struct-same-if-else",
    "BO-struct-same-if-fallthrough", "BO-outcome-equal-status",
    "BO-examples-kind", "BO-examples-raise-id", "BO-examples-skip-with",
    "BO-examples-direct-call-guard", "BO-request-gate",
)
RECORD_REL = Path("collaboration") / "selfdev-mutations.md"


def split_cells(line: str):
    line = line.rstrip("\r\n")
    if not line.lstrip().startswith("|"):
        return None
    text = line.strip()
    cells, buf, in_code, i = [], [], False, 0
    while i < len(text):
        ch = text[i]
        if ch == "`":
            j = i
            while j < len(text) and text[j] == "`":
                j += 1
            run = text[i:j]
            buf.append(run)
            if len(run) == 1:
                in_code = not in_code
            i = j
            continue
        if ch == "|" and not in_code:
            cells.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    cells.append("".join(buf))
    if cells and cells[0].strip() == "":
        cells = cells[1:]
    if cells and cells[-1].strip() == "":
        cells = cells[:-1]
    return [c.strip() for c in cells]


def is_separator(cells) -> bool:
    return bool(cells) and all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells)


def clean_cell(cell: str) -> str:
    value = cell.strip()
    if len(value) >= 2 and value.startswith("`") and value.endswith("`"):
        value = value[1:-1].strip()
    return value


def parse_rows(text: str):
    blocks = []
    current = []
    for idx, line in enumerate(text.splitlines()):
        cells = split_cells(line)
        if cells is None:
            if current:
                blocks.append(current)
                current = []
        else:
            current.append((idx, line, cells))
    if current:
        blocks.append(current)
    rows = []
    for block in blocks:
        header = None
        for idx, line, cells in block:
            if header is None:
                if is_separator(cells):
                    continue
                header = cells
                continue
            if is_separator(cells) or len(cells) < 2:
                continue
            rid = clean_cell(cells[0])
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", rid) or rid.upper() == "ID":
                continue
            rows.append({"line_idx": idx, "line": line, "cells": cells,
                         "id": rid, "header": header})
    return rows


def collect_test_methods(checkout: Path):
    methods = {}
    files = list((checkout / "naroth" / "tests").glob("test_*.py"))
    files += list((checkout / "naroth").glob("test_*.py"))
    for path in files:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test_"):
                        methods.setdefault(item.name, set()).add((path, node.name))
    return methods


def test_cells_for(row):
    header = row["header"]
    cells = row["cells"]
    picked = []
    for i, h in enumerate(header):
        if i < len(cells) and re.search(r"test|guard|killing|focused", h, re.I):
            picked.append((h, cells[i]))
    if picked:
        return picked
    for i, cell in enumerate(cells[1:], 1):
        if "test_" in cell or "::" in cell:
            picked.append((header[i] if i < len(header) else f"col{i}", cell))
    return picked


def validate_test_cell(value: str, methods) -> tuple[bool, str]:
    raw = clean_cell(value)
    if not raw:
        return False, "empty test cell"
    if re.search(r"(?<![A-Za-z0-9_])est_[A-Za-z0-9_]+", raw):
        return False, f"truncated method name in {raw!r}"
    if "::" in raw:
        path_part, _, qual = raw.partition("::")
        parts = [p for p in qual.split(".") if p]
        method = parts[-1] if parts else ""
        cls = parts[-2] if len(parts) >= 2 else None
        if method not in methods:
            return False, f"method {method!r} does not exist in {raw!r}"
        if cls is not None and not any(c == cls for _f, c in methods[method]):
            return False, f"class {cls!r} has no method {method!r} in {raw!r}"
        return True, raw
    token = raw.strip("`").strip()
    if re.fullmatch(r"test_[A-Za-z0-9_]+", token):
        return (token in methods), f"method {token!r} exists={token in methods}"
    parts = token.split(".")
    if len(parts) >= 2 and re.fullmatch(r"test_[A-Za-z0-9_]+", parts[-1]):
        method = parts[-1]
        if len(parts) == 2:
            # Class.method without module is the old prefix defect.
            return False, f"method reference lacks module prefix: {raw!r}"
        cls = parts[-2]
        if method not in methods:
            return False, f"method {method!r} does not exist in {raw!r}"
        if not any(c == cls for _f, c in methods[method]):
            return False, f"class {cls!r} has no method {method!r} in {raw!r}"
        return True, raw
    refs = re.findall(r"test_[A-Za-z0-9_]+", raw)
    if refs:
        missing = [r for r in refs if r not in methods]
        return (not missing), f"refs={refs!r} missing={missing!r}"
    return False, f"no test method reference in {raw!r}"


def decode_snippet(cell: str) -> str:
    value = clean_cell(cell)
    # Record encoding uses \n escapes, not \t escapes.
    return value.replace("\\n", "\n")


def run_cmd(cmd, cwd):
    return subprocess.run(cmd, cwd=str(cwd), text=True, capture_output=True,
                          timeout=120, check=False)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True)
    args = parser.parse_args()
    checkout = Path(args.checkout).resolve()
    record_path = checkout / RECORD_REL
    validator = checkout / "collaboration" / "validate_mutations.py"
    results = []

    def check(name, ok, detail=""):
        results.append((name, bool(ok), detail))

    if not record_path.is_file():
        print(f"FAIL record missing: {record_path}")
        return 1
    text = record_path.read_text(encoding="utf-8")
    rows = parse_rows(text)
    methods = collect_test_methods(checkout)
    by_id = {}
    for row in rows:
        by_id.setdefault(row["id"], []).append(row)

    # 1. Recheck the 17 formerly broken targeted-test cells.
    for rid in TARGETS:
        matches = by_id.get(rid, [])
        if len(matches) != 1:
            check(f"cell_{rid}", False, f"row count={len(matches)}")
            continue
        cells = test_cells_for(matches[0])
        if not cells:
            check(f"cell_{rid}", False, f"no test cell in row: {matches[0]['line'][:300]!r}")
            continue
        outcomes = [validate_test_cell(value, methods) for _h, value in cells]
        ok = all(flag for flag, _detail in outcomes)
        detail = "; ".join(
            f"{h}={value!r}:{d}" for (h, value), (flag, d) in zip(cells, outcomes) if not flag
        )
        check(f"cell_{rid}", ok, detail or f"resolved {outcomes!r}")

    # 2. Discover a clean validator invocation on the exact record.
    if not validator.is_file():
        check("validator_exists", False, f"missing {validator}")
    else:
        clean_candidates = [
            [sys.executable, "-B", str(validator), "--record", str(record_path), "--root", str(checkout)],
            [sys.executable, "-B", str(validator), "--record", str(record_path), "--root", str(checkout / "naroth")],
            [sys.executable, "-B", str(validator), "--record", str(record_path)],
            [sys.executable, "-B", str(validator), str(record_path)],
            [sys.executable, "-B", str(validator), "--root", str(checkout)],
            [sys.executable, "-B", str(validator), "--root", str(checkout / "naroth")],
            [sys.executable, "-B", str(validator)],
        ]
        selected = None
        clean_proc = None
        for cwd in (checkout, checkout / "naroth"):
            for cmd in clean_candidates:
                proc = run_cmd(cmd, cwd)
                if proc.returncode == 0:
                    selected = (cmd, cwd)
                    clean_proc = proc
                    break
            if selected:
                break
        check("validator_clean_record_passes", selected is not None,
              "" if selected else "no validator invocation returned 0 on clean record; "
              f"last output={(clean_proc.stdout + clean_proc.stderr) if clean_proc else ''!r}")
        if selected:
            cmd_template, cwd = selected
            has_record_arg = any(str(record_path) in str(x) for x in cmd_template)

            def run_on_record(temp_record: Path):
                if has_record_arg:
                    cmd = [str(temp_record) if str(record_path) in str(x) else x for x in cmd_template]
                    return run_cmd(cmd, cwd)
                backup = record_path.read_bytes()
                try:
                    record_path.write_text(temp_record.read_text(encoding="utf-8"), encoding="utf-8")
                    return run_cmd(cmd_template, cwd)
                finally:
                    record_path.write_bytes(backup)

            def expect_bad(name, rid, temp_record):
                proc = run_on_record(temp_record)
                output = (proc.stdout or "") + (proc.stderr or "")
                check(name, proc.returncode != 0 and rid in output,
                      f"rc={proc.returncode} rid_in_output={rid in output} output={output[-1200:]!r}")

            # Bad row 1: made-up method on a row with a real test reference.
            chosen = None
            for row in rows:
                test_cells = test_cells_for(row)
                if test_cells and any("test_" in v for _h, v in test_cells):
                    chosen = (row, test_cells)
                    break
            if chosen is None:
                check("validator_rejects_made_up_method", False, "no row with a test method found")
            else:
                row, _test_cells = chosen
                new_line = re.sub(r"test_[A-Za-z0-9_]+",
                                  "test_audit_made_up_method_0001", row["line"], count=1)
                if new_line == row["line"]:
                    new_line = row["line"] + " NOTE test_audit_made_up_method_0001"
                lines = text.splitlines()
                lines[row["line_idx"]] = new_line
                with tempfile.TemporaryDirectory() as td:
                    bad = Path(td) / "made-up.md"
                    bad.write_text("\n".join(lines) + "\n", encoding="utf-8")
                    expect_bad("validator_rejects_made_up_method", row["id"], bad)

            # Bad row 2: duplicate id line.
            dup_row = rows[0]
            lines = text.splitlines()
            lines.insert(dup_row["line_idx"] + 1, dup_row["line"])
            with tempfile.TemporaryDirectory() as td:
                bad = Path(td) / "duplicate.md"
                bad.write_text("\n".join(lines) + "\n", encoding="utf-8")
                expect_bad("validator_rejects_duplicate_id", dup_row["id"], bad)

            # Bad row 3: old cell that does not appear exactly once.
            old_row = None
            old_index = None
            for row in rows:
                header = [h.lower() for h in row["header"]]
                candidates = [i for i, h in enumerate(header)
                              if ("old" in h or "before" in h) and i < len(row["cells"])]
                if not candidates:
                    candidates = [i for i, h in enumerate(header)
                                  if "snippet" in h and i < len(row["cells"])]
                if candidates:
                    old_row = row
                    old_index = candidates[0]
                    break
            if old_row is None:
                check("validator_rejects_nonunique_old_cell", False,
                      f"could not identify old snippet column from header {rows[0]['header'] if rows else []!r}")
            else:
                cells = list(old_row["cells"])
                original_cell = cells[old_index]
                stripped = original_cell.strip()
                marker = "AUDIT_OLD_SNIPPET_APPEARS_ZERO_TIMES_0001 = True"
                if stripped.startswith("`") and stripped.endswith("`"):
                    cells[old_index] = "`" + marker + "`"
                else:
                    cells[old_index] = marker
                new_line = "| " + " | ".join(cells) + " |"
                lines = text.splitlines()
                lines[old_row["line_idx"]] = new_line
                with tempfile.TemporaryDirectory() as td:
                    bad = Path(td) / "old-not-once.md"
                    bad.write_text("\n".join(lines) + "\n", encoding="utf-8")
                    expect_bad("validator_rejects_nonunique_old_cell", old_row["id"], bad)

    failed = [item for item in results if not item[1]]
    for name, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if detail and not ok else ""))
    print(f"SUMMARY: checked={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
