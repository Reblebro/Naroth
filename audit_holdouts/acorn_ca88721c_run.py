"""Run exact prior rows, 15 fresh rows, and real-repo files at ca88721c, one fresh CLI process per row."""
import hashlib
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from acorn_ca88721c_rows import ROWS
from acorn_f02e8809_rows import ROWS as F02_ROWS
from acorn_1be4b579_rows import ROWS as OLD_ROWS, OVER_REFUSAL as OLD_OVER
from acorn_414b7ed9_rows import ROWS as ORIG_ROWS

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REAL = HERE / "real_repo_ca88721c"
TARGET = ROOT / ".audit-worktrees" / "acorn-ca88721c" / "naroth"
ACORN = TARGET / "acorn.py"
MODULE = "sample"
TARGET_SOURCE = "def f(a, b=1):\n    return a + b\n"
COMMIT = "ca88721ccf5f6443bb00aef77b097dbab4e64477"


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


def check(item, observed, parsed, parse_error):
    expected = item["expected"]
    reasons = []
    if observed["returncode"] != 0:
        reasons.append("exit %s != 0" % observed["returncode"])
    if parsed is None:
        reasons.append("stdout is not JSON (%s)" % (parse_error or observed["stdout"][:120]))
    else:
        if parsed.get("status") != expected["status"]:
            reasons.append("status %r != %r" % (parsed.get("status"), expected["status"]))
        if "reason" in expected and parsed.get("reason") != expected["reason"]:
            reasons.append("reason %r != %r" % (parsed.get("reason"), expected["reason"]))
        if "matched_calls" in expected and parsed.get("matched_calls") != expected["matched_calls"]:
            reasons.append("matched_calls %r != %r" % (parsed.get("matched_calls"), expected["matched_calls"]))
        if parsed.get("source_executed") is not False:
            reasons.append("source_executed is not false")
        for call in parsed.get("calls", []):
            if call.get("source_executed") is not False:
                reasons.append("call source_executed is not false")
    return reasons


def run_row(work, db, module, sha, item, prefix=""):
    rid = item["id"]
    path = work / (prefix + rid + ".py")
    path.write_bytes(item["source"].encode("utf-8"))
    observed = run_cli([
        "--db", str(db), "inspect-calls",
        "--module", module, "--sha", sha,
        "--source", str(path),
    ])
    parsed = None
    parse_error = None
    if observed["returncode"] == 0:
        try:
            parsed = json.loads(observed["stdout"])
        except ValueError as exc:
            parse_error = str(exc)
    reasons = check(item, observed, parsed, parse_error)
    return {
        "id": rid,
        "category": item["category"],
        "note": item.get("note", ""),
        "expected": item["expected"],
        "source": item.get("source"),
        "passed": not reasons,
        "failure": "; ".join(reasons),
        "returncode": observed["returncode"],
        "stdout": observed["stdout"],
        "stderr": observed["stderr"],
        "result": parsed,
    }


def learn(db, module, function, source):
    result = run_cli([
        "--db", str(db), "learn-signature",
        "--module", module, "--function", function,
        "--provenance", "audit ca88721c real repo check",
        "--source", str(source),
    ])
    if result["returncode"] != 0:
        raise SystemExit("learn-signature %s.%s failed: %s" % (module, function, json.dumps(result)))
    return json.loads(result["stdout"])["source_sha256"]


def main():
    work = Path(tempfile.mkdtemp(prefix="acorn-ca88721c-audit-"))
    db = work / "waypoints.sqlite"
    source_file = work / "sample.py"
    source_file.write_text(TARGET_SOURCE, encoding="utf-8")
    sha = learn(db, MODULE, "f", source_file)

    exact = [item for item in OLD_ROWS + OLD_OVER + F02_ROWS
             if item["id"] in {"N05", "N07", "R10", "O03", "O05"}]
    exact.sort(key=lambda item: item["id"])
    originals = [item for item in ORIG_ROWS if item["id"] in {"B06", "B07", "B08", "B09", "B10"}]
    e_results = [run_row(work, db, MODULE, sha, item, "exact-") for item in exact]
    b_results = [run_row(work, db, MODULE, sha, item, "orig-") for item in originals]
    results = [run_row(work, db, MODULE, sha, item) for item in ROWS[:]]

    # Real public repo files.
    real_hmac_sha = learn(db, "hmac", "new", REAL / "hmac.py")
    real_os_sha = learn(db, "os", "_fspath", REAL / "os.py")
    real_inspect_sha = learn(db, "inspect", "isgeneratorfunction", REAL / "inspect_isgeneratorfunction.py")
    real_specs = [
        ("signer.py", "hmac", real_hmac_sha, "itsdangerous 2.2.0 src/itsdangerous/signer.py"),
        ("click_utils.py", "os", real_os_sha, "click 8.1.7 src/click/utils.py"),
        ("click_termui.py", "inspect", real_inspect_sha, "click 8.1.7 src/click/termui.py"),
    ]
    real_results = []
    for filename, module, msha, origin in real_specs:
        observed = run_cli([
            "--db", str(db), "inspect-calls",
            "--module", module, "--sha", msha,
            "--source", str(REAL / filename),
        ])
        parsed = None
        if observed["returncode"] == 0:
            try:
                parsed = json.loads(observed["stdout"])
            except ValueError:
                parsed = None
        real_results.append({
            "file": filename, "origin": origin, "module": module,
            "returncode": observed["returncode"],
            "stderr": observed["stderr"],
            "status": (parsed or {}).get("status"),
            "reason": (parsed or {}).get("reason"),
            "matched_calls": (parsed or {}).get("matched_calls"),
            "call_statuses": [(c.get("line"), c.get("function"), c.get("status"))
                              for c in (parsed or {}).get("calls", [])],
        })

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
            {"id": r["id"], "category": r["category"], "note": r["note"], "failure": r["failure"],
             "source": r["source"]}
            for r in results if not r["passed"]
        ],
        "exact_N05_N07_R10_O03_O05": [
            {"id": r["id"], "passed": r["passed"], "failure": r["failure"],
             "status": (r["result"] or {}).get("status"),
             "reason": (r["result"] or {}).get("reason"),
             "matched_calls": (r["result"] or {}).get("matched_calls")}
            for r in e_results
        ],
        "b06_to_b10": [
            {"id": r["id"], "passed": r["passed"], "failure": r["failure"],
             "status": (r["result"] or {}).get("status"),
             "reason": (r["result"] or {}).get("reason")}
            for r in b_results
        ],
        "real_repo": real_results,
    }
    target_files = {
        "naroth/acorn.py": hashlib.sha256((TARGET / "acorn.py").read_bytes()).hexdigest(),
        "naroth/test_acorn.py": hashlib.sha256((TARGET / "test_acorn.py").read_bytes()).hexdigest(),
        "naroth/tests/test_acorn_verification.py": hashlib.sha256((TARGET / "tests" / "test_acorn_verification.py").read_bytes()).hexdigest(),
        "README.md": hashlib.sha256((TARGET.parent / "README.md").read_bytes()).hexdigest(),
    }
    (HERE / "acorn_ca88721c_holdouts.json").write_text(
        json.dumps({"target": COMMIT, "exact_N05_N07_R10_O03_O05": e_results,
                    "originals_b06_b10": b_results, "rows": results,
                    "real_repo": real_results}, indent=2) + "\n",
        encoding="utf-8",
    )
    (HERE / "acorn_ca88721c_results.json").write_text(
        json.dumps({
            "target": COMMIT,
            "target_files_sha256": target_files,
            "learn_sha256": sha,
            "summary": summary,
            "results": results,
        }, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
