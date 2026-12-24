#!/usr/bin/env python3
"""Run every mutation-record row on a fresh disposable tree copy.

Each row gets a new copy of the target tree (without .git and __pycache__),
one exact old->new replacement, a syntax check, and a single targeted unittest
method. A row is caught only when the named test actually ran and failed with
an assertion failure (unittest FAIL). Passed tests are survivors. Unittest
ERROR, skipped tests, syntax errors, timeouts, and harness problems are errors.

Outputs one JSONL log and one summary log per batch under --out-dir. Batches are
resumable: completed rows in a partial batch file are skipped on restart.
"""
from __future__ import annotations

import argparse
import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

IGNORE = shutil.ignore_patterns(".git", "__pycache__")
TEST_REL = Path("naroth/tests/test_naroth_cli.py")
MUTATIONS_REL = Path("collaboration/selfdev-mutations.md")


def parse_row(line: str, line_number: int):
    if (not line.startswith("| ") or line.startswith("| ---")
            or line.startswith("| ID ") or line.startswith("| Name ")):
        return None
    try:
        row_id, file_part, rest = line.split(" | ", 2)
        file_name = file_part.strip("`")
        old, new, tail = rest[1:].split("` | `", 2)
        test, status = tail.split("` | ", 1)
    except ValueError as exc:
        raise ValueError(f"row at line {line_number} cannot be parsed: {exc}") from exc
    row_id = row_id.strip("| ").strip()
    test = test.strip().strip("`")
    status = status.strip()
    return {
        "line": line_number,
        "id": row_id,
        "file": file_name,
        "old": old.replace("\\n", "\n"),
        "new": new.replace("\\n", "\n"),
        "test": test,
        "status": status,
    }


def load_rows(base: Path) -> list[dict]:
    text = (base / MUTATIONS_REL).read_text(encoding="utf-8")
    rows = []
    for number, line in enumerate(text.splitlines(), 1):
        row = parse_row(line, number)
        if row is not None:
            rows.append(row)
    return rows


def test_methods(base: Path) -> dict[str, list[str]]:
    path = base / TEST_REL
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    methods: dict[str, list[str]] = {}
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test_"):
                methods.setdefault(item.name, []).append(node.name)
    return methods


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def tree_manifest(root: Path) -> dict[str, str]:
    manifest = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if ".git" in rel.parts or "__pycache__" in rel.parts:
            continue
        manifest[rel.as_posix()] = sha256_bytes(path.read_bytes())
    return manifest


def manifest_digest(manifest: dict[str, str]) -> str:
    h = hashlib.sha256()
    for path, digest in sorted(manifest.items()):
        h.update(path.encode("utf-8"))
        h.update(b"\0")
        h.update(digest.encode("ascii"))
        h.update(b"\n")
    return h.hexdigest()


def parse_unittest(method: str, text: str, returncode: int, timed_out: bool) -> dict:
    if timed_out:
        return {
            "test_ran": False, "outcome": "timeout", "outcome_detail": "timeout",
            "ran_one": False, "caught": False, "survived": False, "errored": True,
            "detail": "timed out",
        }
    ran_one = re.search(r"^Ran 1 test in ", text, re.M) is not None
    summaries = re.findall(r"^(OK|FAILED)(?: \(([^)]*)\))?\s*$", text, re.M)
    if summaries:
        status, details = summaries[-1]
        counts = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", details or "")}
        failures = counts.get("failures", 0)
        errors = counts.get("errors", 0)
        skipped = counts.get("skipped", 0)
    else:
        status = "none"
        details = ""
        failures = errors = skipped = 0
    detail = ""
    if not ran_one:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        detail = " | ".join(lines[-4:])[:500] or f"rc={returncode}"
    if ran_one and status == "FAILED" and failures >= 1 and errors == 0 and skipped == 0 and returncode != 0:
        return {
            "test_ran": True, "outcome": "FAIL", "outcome_detail": f"failures={failures}",
            "ran_one": ran_one, "caught": True, "survived": False, "errored": False,
            "detail": f"named test ran and failed (failures={failures})",
        }
    if ran_one and status == "OK" and failures == 0 and errors == 0 and skipped == 0 and returncode == 0:
        return {
            "test_ran": True, "outcome": "ok", "outcome_detail": "ok",
            "ran_one": ran_one, "caught": False, "survived": True, "errored": False,
            "detail": "named test ran and passed",
        }
    if ran_one and status == "OK" and skipped >= 1:
        detail = f"named test skipped (skipped={skipped})"
        outcome = f"skipped={skipped}"
    elif ran_one and status == "FAILED" and errors >= 1:
        detail = f"named test ran and errored (failures={failures}, errors={errors})"
        outcome = "ERROR"
    elif ran_one and status == "FAILED":
        detail = f"unexpected FAILED details failures={failures} errors={errors} skipped={skipped} rc={returncode}"
        outcome = "FAILED"
    elif ran_one:
        detail = f"unexpected summary status={status!r} details={details!r} rc={returncode}"
        outcome = "none"
    else:
        outcome = "none"
    return {
        "test_ran": bool(ran_one),
        "outcome": outcome, "outcome_detail": outcome,
        "ran_one": ran_one, "caught": False, "survived": False, "errored": True,
        "detail": detail[:500],
    }


def run_row(base: Path, row: dict, methods: dict[str, list[str]], base_manifest: dict[str, str],
            base_digest: str, timeout: int) -> dict:
    started = time.time()
    record = {
        "row_id": row["id"],
        "file": row["file"],
        "line": row["line"],
        "test_method": row["test"],
        "test_real": bool(methods.get(row["test"])),
        "old_occurrences": None,
        "old_unique": False,
        "mutated_parses": False,
        "test_ran": False,
        "outcome": "none",
        "ran_one": False,
        "caught": False,
        "survived": False,
        "errored": True,
        "restored": False,
        "restored_file": False,
        "restored_tree": False,
        "returncode": None,
        "elapsed_seconds": 0.0,
        "detail": "",
    }
    tmp_parent = Path(tempfile.mkdtemp(prefix="naroth-mut-row-"))
    copy_root = tmp_parent / "tree"
    try:
        shutil.copytree(base, copy_root, ignore=IGNORE)
        source = copy_root / row["file"]
        if not source.is_file():
            record["detail"] = f"source file missing in copy: {row['file']}"
            return record
        original = source.read_bytes()
        base_sha = sha256_bytes(original)
        text = original.decode("utf-8")
        count = text.count(row["old"])
        record["old_occurrences"] = count
        record["old_unique"] = count == 1
        if count != 1:
            record["detail"] = f"old text occurs {count} times, expected 1"
            return record
        if not record["test_real"]:
            record["detail"] = f"named test method does not exist: {row['test']}"
            return record
        mutated_text = text.replace(row["old"], row["new"], 1)
        mutated = mutated_text.encode("utf-8")
        source.write_bytes(mutated)
        if source.suffix == ".py":
            try:
                ast.parse(mutated_text, filename=row["file"])
                record["mutated_parses"] = True
            except (SyntaxError, ValueError, RecursionError) as exc:
                record["detail"] = f"mutated source does not parse: {exc}"
                return record
        else:
            record["mutated_parses"] = True

        class_name = methods[row["test"]][0]
        test_id = f"tests.test_naroth_cli.{class_name}.{row['test']}"
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env.setdefault("GIT_CONFIG_COUNT", "1")
        env.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
        env.setdefault("GIT_CONFIG_VALUE_0", "*")
        cmd = [sys.executable, "-B", "-m", "unittest", "-q", test_id]
        timed_out = False
        try:
            proc = subprocess.run(
                cmd, cwd=str(copy_root / "naroth"), env=env, text=True,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                timeout=timeout, check=False,
            )
            returncode = proc.returncode
            output = proc.stdout or ""
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            returncode = None
            output = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        parsed = parse_unittest(row["test"], output, returncode if returncode is not None else -1, timed_out)
        record.update(parsed)
        record["returncode"] = returncode
        if record["caught"]:
            record["errored"] = False
        elif record["survived"]:
            record["errored"] = False
        return record
    finally:
        # Restore the mutated file and verify the disposable copy matches base.
        if "source" in locals() and "original" in locals():
            try:
                source.write_bytes(original)
                restored_file = sha256_bytes(source.read_bytes()) == sha256_bytes(original)
                restored_tree = manifest_digest(tree_manifest(copy_root)) == base_digest
                record["restored_file"] = restored_file
                record["restored_tree"] = restored_tree
                record["restored"] = bool(restored_file and restored_tree)
            except Exception as exc:
                record["detail"] = (record["detail"] + " restore error: " + repr(exc))[:500]
        record["elapsed_seconds"] = round(time.time() - started, 3)
        shutil.rmtree(tmp_parent, ignore_errors=True)


def summarize(batch_no: int, records: list[dict], expected: int, base_clean_before: bool,
              base_clean_after: bool) -> dict:
    caught = [r["row_id"] for r in records if r["caught"]]
    survived = [r["row_id"] for r in records if r["survived"]]
    errors = [r for r in records if r["errored"]]
    restored = [r["row_id"] for r in records if r["restored"]]
    real_method = [r["row_id"] for r in records if r["test_real"]]
    return {
        "batch": batch_no,
        "rows_expected": expected,
        "rows_run": len(records),
        "caught_count": len(caught),
        "survived_count": len(survived),
        "errored_count": len(errors),
        "restored_count": len(restored),
        "test_real_count": len(real_method),
        "caught_ids": caught,
        "survivor_ids": survived,
        "error_ids": [r["row_id"] for r in errors],
        "error_details": {r["row_id"]: r["detail"] for r in errors},
        "skipped_ids": [r["row_id"] for r in records if r["outcome"].startswith("skipped")],
        "base_tree_clean_before": base_clean_before,
        "base_tree_clean_after": base_clean_after,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, type=Path)
    parser.add_argument("--base-commit", required=True)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--batch-size", type=int, default=20)
    parser.add_argument("--only-batch", type=int, default=0)
    parser.add_argument("--max-batches", type=int, default=0)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    base = args.base.resolve()
    package_root = base.parent
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=str(base), text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    env = dict(os.environ)
    env.setdefault("GIT_CONFIG_COUNT", "1")
    env.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    env.setdefault("GIT_CONFIG_VALUE_0", "*")
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=str(base), env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if head.returncode != 0 or head.stdout.strip() != args.base_commit:
        print(f"base commit mismatch: expected {args.base_commit}, got {head.stdout.strip()!r}", file=sys.stderr)
        return 2
    rows = load_rows(base)
    methods = test_methods(base)
    if len(rows) != 1029:
        print(f"row count changed: expected 1029, got {len(rows)}", file=sys.stderr)
        return 2
    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    base_manifest = tree_manifest(base)
    base_digest = manifest_digest(base_manifest)
    total_batches = (len(rows) + args.batch_size - 1) // args.batch_size
    batches = list(range(1, total_batches + 1))
    if args.only_batch:
        batches = [args.only_batch]
    elif args.max_batches:
        batches = batches[:args.max_batches]
    for batch_no in batches:
        start = (batch_no - 1) * args.batch_size
        batch_rows = rows[start:start + args.batch_size]
        part_path = out_dir / f"batch_{batch_no:04d}.partial.jsonl"
        done_path = out_dir / f"batch_{batch_no:04d}.jsonl"
        summary_path = out_dir / f"batch_{batch_no:04d}_summary.txt"
        if done_path.exists() and not args.force:
            print(f"batch {batch_no}: already complete ({done_path.name})", flush=True)
            continue
        records = []
        if part_path.exists() and not args.force:
            for line in part_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    try:
                        records.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
            completed_ids = {r.get("row_id") for r in records}
            records = [r for r in records if r.get("row_id") in {x["id"] for x in batch_rows}]
        else:
            completed_ids = set()
            part_path.write_text("", encoding="utf-8")
        base_clean_before = manifest_digest(tree_manifest(base)) == base_digest
        print(f"batch {batch_no}/{total_batches}: rows {start + 1}-{start + len(batch_rows)} "
              f"({len(records)} already done)", flush=True)
        pending = [(offset, row) for offset, row in enumerate(batch_rows, 1)
                   if row["id"] not in completed_ids]
        def save_record(offset, row, record):
            record["batch"] = batch_no
            records.append(record)
            with part_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, sort_keys=True) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            print(f"  {batch_no}.{offset} {row['id']}: "
                  f"{'caught' if record['caught'] else 'survived' if record['survived'] else 'ERROR'}"
                  f" restored={record['restored']} real={record['test_real']} "
                  f"t={record['elapsed_seconds']}s", flush=True)
        if args.workers > 1 and len(pending) > 1:
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                futures = {
                    pool.submit(run_row, base, row, methods, base_manifest,
                                base_digest, args.timeout): (offset, row)
                    for offset, row in pending
                }
                for future in as_completed(futures):
                    offset, row = futures[future]
                    save_record(offset, row, future.result())
        else:
            for offset, row in pending:
                save_record(offset, row, run_row(
                    base, row, methods, base_manifest, base_digest, args.timeout))
        by_id = {r["row_id"]: r for r in records}
        ordered = [by_id[row["id"]] for row in batch_rows if row["id"] in by_id]
        base_clean_after = manifest_digest(tree_manifest(base)) == base_digest
        summary = summarize(batch_no, ordered, len(batch_rows), base_clean_before, base_clean_after)
        done_path.write_text(
            "".join(json.dumps(r, sort_keys=True) + "\n" for r in ordered),
            encoding="utf-8",
        )
        lines = [
            f"batch {batch_no}: rows={summary['rows_run']}/{summary['rows_expected']} "
            f"caught={summary['caught_count']} survived={summary['survived_count']} "
            f"errored={summary['errored_count']} restored={summary['restored_count']} "
            f"test_real={summary['test_real_count']} "
            f"base_clean={summary['base_tree_clean_before']}/{summary['base_tree_clean_after']}",
        ]
        for row in ordered:
            lines.append(
                f"{row['row_id']} | status={'caught' if row['caught'] else 'survived' if row['survived'] else 'errored'}"
                f" | caught={'yes' if row['caught'] else 'no'}"
                f" | restored={'yes' if row['restored'] else 'no'}"
                f" | test_real={'yes' if row['test_real'] else 'no'}"
                f" | outcome={row['outcome']} | rc={row['returncode']} "
                f"| seconds={row['elapsed_seconds']} | {row['detail']}"
            )
        summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        if part_path.exists():
            part_path.unlink()
        print(f"batch {batch_no}: complete caught={summary['caught_count']} "
              f"survived={summary['survived_count']} errored={summary['errored_count']} "
              f"restored={summary['restored_count']}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
