#!/usr/bin/env python3
"""Holdout for the 36 SP-* mutation rows: every SP mutant must die.

Run from the audit workspace:

    python3 -B audit_holdouts/selfdev_sp_mutation_holdout.py --checkout <path>

The script parses collaboration/selfdev-mutations.md, applies each SP-* row to
the exact source file in a disposable checkout, runs the named targeted test,
and requires a non-zero exit with no SyntaxError/IndentationError. The source
file is restored in a finally block on every row.
"""
from __future__ import annotations

import argparse
import ast
import os
import re
import subprocess
import sys
from pathlib import Path

RECORD_REL = Path("collaboration") / "selfdev-mutations.md"


def split_cells(line: str):
    text = line.strip()
    if not text.startswith("|"):
        return None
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


def is_separator(cells):
    return bool(cells) and all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells)


def clean_cell(cell: str) -> str:
    value = cell.strip()
    if len(value) >= 2 and value.startswith("`") and value.endswith("`"):
        value = value[1:-1].strip()
    return value


def parse_rows(text: str):
    rows = []
    header = None
    for line in text.splitlines():
        cells = split_cells(line)
        if cells is None:
            header = None
            continue
        if is_separator(cells):
            continue
        if header is None:
            header = cells
            continue
        rid = clean_cell(cells[0])
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", rid) or rid.upper() == "ID":
            continue
        rows.append({"id": rid, "cells": cells, "header": header, "line": line})
    return rows


def header_index(header, patterns, cells):
    for i, h in enumerate(header):
        if any(re.search(p, h, re.I) for p in patterns) and i < len(cells):
            return i
    return None


def decode_snippet(cell: str) -> str:
    return clean_cell(cell).replace("\\n", "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True)
    args = parser.parse_args()
    checkout = Path(args.checkout).resolve()
    os.environ.setdefault("GIT_CONFIG_COUNT", "1")
    os.environ.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    os.environ.setdefault("GIT_CONFIG_VALUE_0", "*")
    record = checkout / RECORD_REL
    results = []

    def check(name, ok, detail=""):
        results.append((name, bool(ok), detail))

    if not record.is_file():
        print(f"FAIL record missing: {record}")
        return 1
    rows = [r for r in parse_rows(record.read_text(encoding="utf-8")) if r["id"].startswith("SP-")]
    ids = [r["id"] for r in rows]
    check("sp_row_count_is_36", len(rows) == 36, f"found {len(rows)} SP rows")
    check("sp_ids_unique", len(set(ids)) == len(ids),
          f"duplicates={sorted({i for i in ids if ids.count(i) > 1})}")

    naroth = checkout / "naroth"
    for row in rows:
        rid = row["id"]
        cells = row["cells"]
        header = row["header"]
        file_idx = header_index(header, (r"file|path|source",), cells)
        old_idx = header_index(header, (r"old|before",), cells)
        new_idx = header_index(header, (r"new|after|mutat",), cells)
        test_idx = header_index(header, (r"test|guard|kill|focused",), cells)
        if old_idx is None or new_idx is None:
            # Fallback: cell containing " -> " or old/new code spans.
            arrow = [i for i, c in enumerate(cells) if " -> " in c]
            if arrow:
                idx = arrow[0]
                old_part, _, new_part = cells[idx].partition(" -> ")
                old_snip = decode_snippet(old_part)
                new_snip = decode_snippet(new_part)
            else:
                check(f"{rid}_shape", False, f"cannot find old/new cells in {cells!r}")
                continue
        else:
            old_snip = decode_snippet(cells[old_idx])
            new_snip = decode_snippet(cells[new_idx])
        if file_idx is not None:
            file_text = clean_cell(cells[file_idx])
            match = re.search(r"([A-Za-z0-9_./-]+\.py)", file_text)
            rel = match.group(1) if match else file_text
        else:
            joined = " ".join(cells)
            match = re.search(r"([A-Za-z0-9_./-]+\.py)", joined)
            rel = match.group(1) if match else ""
        candidates = [checkout / rel, checkout / "naroth" / rel,
                      checkout / "naroth" / Path(rel).name]
        source = next((p for p in candidates if p.is_file()), None)
        if source is None:
            check(f"{rid}_file", False, f"cannot resolve source {rel!r}")
            continue
        if test_idx is not None:
            test_text = clean_cell(cells[test_idx])
        else:
            joined = " ".join(cells)
            match = re.search(r"test_[A-Za-z0-9_]+", joined)
            test_text = match.group(0) if match else ""
        method_match = re.search(r"(test_[A-Za-z0-9_]+)", test_text)
        if not method_match:
            check(f"{rid}_test_ref", False, f"no test method in {test_text!r}")
            continue
        method = method_match.group(1)
        if "::" in test_text and "." in test_text.split("::")[-1]:
            qual = test_text.split("::")[-1]
            parts = [p for p in qual.split(".") if p]
            unittest_ref = None
            module = None
            if len(parts) >= 3:
                module = ".".join(parts[:-2])
                unittest_ref = module + "." + ".".join(parts[-2:])
            elif len(parts) == 2:
                module = "tests.test_naroth_cli"
                unittest_ref = module + "." + ".".join(parts)
        elif "." in test_text:
            parts = [p for p in test_text.split(".") if p]
            if len(parts) >= 3:
                unittest_ref = test_text
            else:
                unittest_ref = "tests.test_naroth_cli.NarothCliTests." + method
        else:
            module = "tests.test_naroth_cli" if (naroth / "tests" / "test_naroth_cli.py").is_file() else None
            if module and re.search(r"class\s+NarothCliTests\b", (naroth / "tests" / "test_naroth_cli.py").read_text(errors="replace")):
                unittest_ref = f"{module}.NarothCliTests.{method}"
            else:
                unittest_ref = f"tests.test_naroth_cli.NarothCliTests.{method}"
        source_text = source.read_text(encoding="utf-8")
        count = source_text.count(old_snip)
        valid_syntax = True
        try:
            ast.parse(source_text, filename=str(source))
            mutated = source_text.replace(old_snip, new_snip, 1) if count == 1 else None
            if mutated is not None:
                ast.parse(mutated, filename=str(source))
        except SyntaxError:
            valid_syntax = False
        check(f"{rid}_old_unique_and_mutated_parse",
              count == 1 and old_snip != new_snip and valid_syntax,
              f"count={count} old={old_snip[:80]!r} new={new_snip[:80]!r} syntax={valid_syntax}")
        if count != 1 or old_snip == new_snip or not valid_syntax:
            continue
        original = source.read_bytes()
        try:
            source.write_text(mutated, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-B", "-m", "unittest", "-q", unittest_ref],
                cwd=str(naroth), text=True, capture_output=True, timeout=120, check=False)
            output = (proc.stdout or "") + (proc.stderr or "")
            syntax_error = ("SyntaxError" in output or "IndentationError" in output)
            check(f"{rid}_mutant_dies",
                  proc.returncode != 0 and not syntax_error,
                  f"rc={proc.returncode} syntax_error={syntax_error} ref={unittest_ref} "
                  f"output={output[-500:]!r}")
        finally:
            source.write_bytes(original)
        check(f"{rid}_source_restored", source.read_bytes() == original,
              "source bytes did not restore")

    failed = [item for item in results if not item[1]]
    for name, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if not ok else ""))
    print(f"SUMMARY: checked={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
