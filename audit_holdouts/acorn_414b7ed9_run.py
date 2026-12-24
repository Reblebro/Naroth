"""Run the 50 fresh hidden Acorn holdouts at 414b7ed9, one fresh CLI process per row."""
import hashlib
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from acorn_414b7ed9_rows import ROWS

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TARGET = ROOT / ".audit-worktrees" / "acorn-414b7ed9" / "naroth"
ACORN = TARGET / "acorn.py"
MODULE = "sample"
TARGET_SOURCE = "def f(a, b=1):\n    return a + b\n"
COMMIT = "414b7ed9e659f3ccbad29b644b214a66a1c5b0b2"


def run_cli(args, timeout=60):
    started = time.time()
    proc = subprocess.run(
        [sys.executable, "-B", str(ACORN), *args],
        cwd=str(TARGET),
        capture_output=True,
        timeout=timeout,
    )
    return {
        "returncode": proc.returncode,
        "stdout": proc.stdout.decode("utf-8", "replace"),
        "stderr": proc.stderr.decode("utf-8", "replace"),
        "seconds": round(time.time() - started, 3),
    }


def main():
    work = Path(tempfile.mkdtemp(prefix="acorn-414b7ed9-audit-"))
    db = work / "waypoints.sqlite"
    source_file = work / "sample.py"
    source_file.write_text(TARGET_SOURCE, encoding="utf-8")
    learned = run_cli([
        "--db", str(db), "learn-signature",
        "--module", MODULE, "--function", "f",
        "--provenance", "audit fresh hidden holdouts 414b7ed9",
        "--source", str(source_file),
    ])
    if learned["returncode"] != 0:
        raise SystemExit("learn-signature failed: " + json.dumps(learned))
    sha = json.loads(learned["stdout"])["source_sha256"]

    rows_out = []
    results = []
    for item in ROWS:
        rid = item["id"]
        if "source_hex" in item:
            raw = bytes.fromhex(item["source_hex"])
            source_repr = raw.hex()
        else:
            raw = item["source"].encode("utf-8")
            source_repr = item["source"]
        path = work / (rid + ".py")
        path.write_bytes(raw)
        observed = run_cli([
            "--db", str(db), "inspect-calls",
            "--module", MODULE, "--sha", sha,
            "--source", str(path),
        ])
        parsed = None
        parse_error = None
        if observed["returncode"] == 0:
            try:
                parsed = json.loads(observed["stdout"])
            except ValueError as exc:
                parse_error = str(exc)

        expected = item["expected"]
        reasons = []
        if "exit" in expected:
            if observed["returncode"] != expected["exit"]:
                reasons.append("exit %s != %s" % (observed["returncode"], expected["exit"]))
            if expected.get("stdout_empty") and observed["stdout"] != "":
                reasons.append("stdout not empty")
            for text in expected.get("stderr_contains", []):
                if text not in observed["stderr"]:
                    reasons.append("stderr missing %r" % text)
            for text in expected.get("stderr_not_contains", []):
                if text in observed["stderr"]:
                    reasons.append("stderr contains %r" % text)
        else:
            if observed["returncode"] != 0:
                reasons.append("exit %s != 0" % observed["returncode"])
            if parsed is None:
                reasons.append("stdout is not JSON (%s)" % (parse_error or observed["stdout"][:120]))
            else:
                if parsed.get("status") != expected["status"]:
                    reasons.append("status %r != %r" % (parsed.get("status"), expected["status"]))
                if expected.get("reason_nonempty") and not parsed.get("reason"):
                    reasons.append("refusal has no reason")
                if "matched_calls" in expected and parsed.get("matched_calls") != expected["matched_calls"]:
                    reasons.append("matched_calls %r != %r" % (parsed.get("matched_calls"), expected["matched_calls"]))
                if parsed.get("source_executed") is not False:
                    reasons.append("source_executed is not false")
                for call in parsed.get("calls", []):
                    if call.get("source_executed") is not False:
                        reasons.append("call source_executed is not false")

        passed = not reasons
        rows_out.append({
            "id": rid,
            "category": item["category"],
            "note": item.get("note", ""),
            "expected": expected,
            "source": item.get("source"),
            "source_hex": item.get("source_hex"),
            "source_sha256": hashlib.sha256(raw).hexdigest(),
        })
        results.append({
            "id": rid,
            "category": item["category"],
            "note": item.get("note", ""),
            "expected": expected,
            "passed": passed,
            "failure": "; ".join(reasons),
            "returncode": observed["returncode"],
            "stdout": observed["stdout"],
            "stderr": observed["stderr"],
            "seconds": observed["seconds"],
            "result": parsed,
        })

    (HERE / "acorn_414b7ed9_holdouts.json").write_text(
        json.dumps({"target": COMMIT, "rows": rows_out}, indent=2) + "\n",
        encoding="utf-8",
    )
    categories = {}
    for result in results:
        bucket = categories.setdefault(result["category"], {"passed": 0, "total": 0})
        bucket["total"] += 1
        if result["passed"]:
            bucket["passed"] += 1
    summary = {
        "total": len(results),
        "passed": sum(1 for r in results if r["passed"]),
        "failed": sum(1 for r in results if not r["passed"]),
        "by_category": categories,
        "failed_rows": [
            {"id": r["id"], "category": r["category"], "note": r["note"], "failure": r["failure"]}
            for r in results if not r["passed"]
        ],
    }
    (HERE / "acorn_414b7ed9_results.json").write_text(
        json.dumps({
            "target": COMMIT,
            "target_files_sha256": {
                "naroth/acorn.py": hashlib.sha256((TARGET / "acorn.py").read_bytes()).hexdigest(),
                "naroth/test_acorn.py": hashlib.sha256((TARGET / "test_acorn.py").read_bytes()).hexdigest(),
                "naroth/tests/test_acorn_verification.py": hashlib.sha256((TARGET / "tests" / "test_acorn_verification.py").read_bytes()).hexdigest(),
                "README.md": hashlib.sha256((TARGET.parent / "README.md").read_bytes()).hexdigest(),
            },
            "learn_sha256": sha,
            "summary": summary,
            "results": results,
        }, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
