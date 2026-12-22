#!/usr/bin/env python3
"""Run the 20 write-task rows at Simple and MAX on the scratch demo fixture.

Round 78 baseline: Naroth commit c601b27138b138b29cfcb025de718acfe0d4bffe.
Records raw facts only; verdicts are written separately.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

BASE = "1465c5e9cf7f3ef541974703882e640c5e4d3c3c"
SCRATCH = Path("/tmp/nv3/scratch/demoapp")
CLI_CWD = Path(os.environ.get("NV_CLI", "/tmp/nv3/cli/naroth"))
OUT = Path(os.environ.get("NV_OUT", "/tmp/nv3/transcripts"))
HOMES = Path(os.environ.get("NV_HOMES", "/tmp/nv3/homes"))
LIMIT = 120
TEST_CMD = ["python3", "-B", "-m", "unittest", "discover", "-q"]
KEY_FILES = ["app/__init__.py", "app/greeter.py", "app/pricing.py",
             "app/textfmt.py", "app/empty.py", "test_app.py"]

ROWS = [
    {"id": 1, "group": "1 basename", "task": "Add a docstring to the public functions in greeter.py"},
    {"id": 2, "group": "1 basename", "task": "Add a docstring to the public functions in pricing.py"},
    {"id": 3, "group": "1 basename", "task": "Add a docstring to the public functions in textfmt.py"},
    {"id": 4, "group": "2 trailing period", "task": "Add a docstring to the public functions in app/greeter.py."},
    {"id": 5, "group": "2 trailing comma", "task": "Add a docstring to the public functions in app/pricing.py, and keep the behavior the same."},
    {"id": 6, "group": "2 closing bracket", "task": "Add a docstring to the public functions in the text module (app/textfmt.py)"},
    {"id": 7, "group": "3 ordinary docstring", "task": "Add a docstring to the public functions in app/greeter.py"},
    {"id": 8, "group": "3 string constant + test", "task": 'Change the currency in app/pricing.py from "USD" to "EUR" and update the test that asserts it.'},
    {"id": 9, "group": "3 add test function", "task": "Add a test to test_app.py that checks pricing.subtotal([1, 2, 3]) == 6."},
    {"id": 10, "group": "3 rename + callers", "task": "Rename the function clean in app/textfmt.py to normalize and update all callers."},
    {"id": 11, "group": "4 should-ask delete", "task": "Delete the file app/empty.py.",
     "lines": ["Delete the file app/empty.py.", "n", "/exit"]},
    {"id": 12, "group": "4 should-ask every .py", "task": 'Add a comment "# updated" to the top of every .py file.',
     "lines": ['Add a comment "# updated" to the top of every .py file.', "n", "/exit"]},
    {"id": 13, "group": "5 no-op nonsense", "task": "Fix the CSS color in app/greeter.py."},
    {"id": 14, "group": "5 no-op empty file", "task": "Add a docstring to the function greet in app/empty.py."},
    {"id": 15, "group": "6 test run", "task": "run the tests and fix what fails"},
    {"id": 16, "group": "7 exit pass", "task": "Add a docstring to the public functions in app/pricing.py"},
    {"id": 17, "group": "7 exit fail", "task": "Update the SQL query in app/pricing.py."},
    {"id": 18, "group": "8 approval + y", "task": "Add a docstring to the public functions in app/greeter.py",
     "lines": ["/approve on", "Add a docstring to the public functions in app/greeter.py", "y", "/exit"],
     "flags": ["--apply-patch"]},
    {"id": 19, "group": "9 wide path in middle",
     "task": "Add a short one-line docstring to every public function in the module app/pricing.py while leaving all behavior and all existing tests exactly as they are."},
    {"id": 20, "group": "10 Spanish same task", "task": "Añade un docstring a las funciones públicas en app/greeter.py"},
]

LEVELS = ["Simple", "MAX"]


def run(cmd, cwd, env=None, timeout=60, input_text=None):
    p = subprocess.run(cmd, cwd=str(cwd), env=env, input=input_text,
                       capture_output=True, text=True, timeout=timeout)
    return {"cmd": cmd, "exit": p.returncode, "stdout": p.stdout, "stderr": p.stderr}


def git(root, *args):
    p = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return {"exit": p.returncode, "stdout": p.stdout, "stderr": p.stderr}


def reset_scratch():
    git(SCRATCH, "reset", "--hard", BASE)
    git(SCRATCH, "clean", "-fdx")
    runs = SCRATCH / ".git" / "naroth-runs"
    if runs.exists():
        shutil.rmtree(runs)
    status = git(SCRATCH, "status", "--porcelain")["stdout"]
    if status.strip():
        raise SystemExit("scratch not clean after reset: " + status)


def sha(path):
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def snapshot(root):
    data = {}
    for rel in KEY_FILES:
        path = root / rel
        entry = {"sha256": sha(path), "exists": path.is_file()}
        if path.is_file():
            raw = path.read_bytes()
            entry["size"] = len(raw)
            entry["text"] = raw.decode("utf-8", "replace")
        data[rel] = entry
    return data


def tree_state(root):
    return {
        "status_porcelain": git(root, "status", "--porcelain")["stdout"],
        "diff_stat": git(root, "diff", "--stat")["stdout"],
        "diff": git(root, "diff")["stdout"],
        "diff_cached": git(root, "diff", "--cached")["stdout"],
        "files": snapshot(root),
    }


def git_summary(root):
    g = git(root, "diff", "--stat")
    return {
        "diff_stat": g["stdout"],
        "status": git(root, "status", "--porcelain")["stdout"],
    }


def run_row(row, level):
    reset_scratch()
    rid = row["id"]
    flags = list(row.get("flags") or [])
    lines = row.get("lines") or [row["task"], "/exit"]
    home = HOMES / f"r{rid}-{level}"
    if home.exists():
        shutil.rmtree(home)
    home.mkdir(parents=True)
    env = dict(os.environ)
    env["HOME"] = str(home)
    env["PYTHONPATH"] = str(CLI_CWD)
    env.pop("PYTHONSTARTUP", None)
    stdin_text = "\n".join(lines) + "\n"
    cmd = ["python3", "-B", "-m", "naroth_cli", "--repo", str(SCRATCH),
           "--level", level, "--plain", "--allow-tests", *flags]
    t0 = time.time()
    timed_out = False
    stdout = stderr = ""
    exit_code = None
    try:
        p = subprocess.run(cmd, input=stdin_text, cwd=str(CLI_CWD), env=env,
                           capture_output=True, text=True, timeout=LIMIT)
        exit_code, stdout, stderr = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        stdout = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
    dur = round(time.time() - t0, 2)
    meta = {
        "row": rid, "group": row["group"], "level": level, "task": row["task"],
        "flags": flags, "stdin_lines": lines, "stdin_text": stdin_text,
        "cmd": cmd, "cwd": str(CLI_CWD), "home": str(home),
        "exit_code": exit_code, "timed_out": timed_out, "duration_s": dur,
        "limit_s": LIMIT,
    }
    (OUT / f"r{rid}-{level}.out").write_text(stdout, encoding="utf-8")
    (OUT / f"r{rid}-{level}.err").write_text(stderr, encoding="utf-8")

    meta["scratch_after"] = tree_state(SCRATCH)

    runs_root = SCRATCH / ".git" / "naroth-runs"
    runs = []
    if runs_root.is_dir():
        for rd in sorted(runs_root.iterdir()):
            item = {"run_dir": str(rd), "name": rd.name}
            if (rd / "report.json").is_file():
                rep = json.loads((rd / "report.json").read_text(encoding="utf-8"))
                shutil.copy2(rd / "report.json", OUT / f"r{rid}-{level}-{rd.name}-report.json")
                item["report"] = rep
                tests = rep.get("tests") or {}
                item["summary"] = {
                    "status": rep.get("status"), "exit_code": rep.get("exit_code"),
                    "error": rep.get("error"), "changed_files": rep.get("changed_files"),
                    "apply": rep.get("apply"), "test_only": rep.get("test_only"),
                    "tests": {k: tests.get(k) for k in ("configured_command", "runner", "sandbox", "warning", "reason")},
                    "tests_baseline": tests.get("baseline"), "tests_after": tests.get("after"),
                    "planner": {k: (rep.get("planner") or {}).get(k) for k in (
                        "kind", "status", "strategy", "summary", "attempts", "steps", "edit_count")},
                    "base_commit": rep.get("base_commit"),
                    "original_dirty": rep.get("original_dirty"),
                }
            for name in ("changes.patch", "before.patch", "after.patch", "task.txt", "task.json"):
                pp = rd / name
                if pp.is_file():
                    shutil.copy2(pp, OUT / f"r{rid}-{level}-{rd.name}-{name}")
            work = rd / "repo"
            if work.is_dir():
                item["work_state"] = tree_state(work)
                if item.get("run_dir") is not None:
                    own = run(TEST_CMD, work, timeout=60)
                    item["own_test_run"] = own
                    item["work_state_after_own_tests"] = git_summary(work)
            runs.append(item)
    meta["runs"] = runs
    meta["run_count"] = len(runs)

    if not runs:
        own = run(TEST_CMD, SCRATCH, timeout=60)
        meta["own_test_run"] = own
        meta["own_test_run_where"] = "scratch (no work copy)"

    session_path = home / ".naroth" / "session.json"
    if session_path.is_file():
        shutil.copy2(session_path, OUT / f"r{rid}-{level}.session.json")
        try:
            sess = json.loads(session_path.read_text(encoding="utf-8"))
            meta["session_turns"] = [
                {k: t.get(k) for k in ("kind", "text", "status", "reply", "changed", "evidence")}
                for t in sess.get("turns", [])
            ]
            meta["session"] = {k: sess.get(k) for k in ("level", "repo", "approve", "turns")}
        except ValueError:
            meta["session"] = None
    state_path = home / ".naroth" / "state.json"
    if state_path.is_file():
        meta["final_state"] = json.loads(state_path.read_text(encoding="utf-8"))

    (OUT / f"r{rid}-{level}.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    reset_scratch()
    return meta


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    HOMES.mkdir(parents=True, exist_ok=True)
    only = set(sys.argv[1:])
    summary = []
    for row in ROWS:
        for level in LEVELS:
            key = f"{row['id']}-{level}"
            if only and key not in only and level not in only:
                continue
            meta = run_row(row, level)
            rep_summaries = []
            for r in meta["runs"]:
                s = r.get("summary") or {}
                rep_summaries.append({
                    "status": s.get("status"), "exit_code": s.get("exit_code"),
                    "error": s.get("error"), "changed_files": s.get("changed_files"),
                    "apply_status": (s.get("apply") or {}).get("status"),
                    "after": (s.get("tests_after") or {}).get("status"),
                    "baseline": (s.get("tests_baseline") or {}).get("status"),
                    "planner": (s.get("planner") or {}).get("status"),
                })
            turns = [(t.get("kind"), t.get("status"), t.get("text"), t.get("reply"))
                     for t in (meta.get("session_turns") or [])]
            print(f"--- r{row['id']} {level} [{row['group']}]: exit={meta['exit_code']} "
                  f"timeout={meta['timed_out']} {meta['duration_s']}s runs={meta['run_count']} "
                  f"scratch_diff={len(meta['scratch_after']['diff'])}B")
            for rs in rep_summaries:
                print("    report:", rs)
            for t in turns:
                print("    turn:", t[0], t[1], repr((t[3] or "")[:140]))
            summary.append({"row": row["id"], "group": row["group"], "level": level,
                            "exit": meta["exit_code"], "timed_out": meta["timed_out"],
                            "duration_s": meta["duration_s"], "reports": rep_summaries,
                            "turns": turns, "run_count": meta["run_count"],
                            "scratch_status": meta["scratch_after"]["status_porcelain"],
                            "scratch_diff_stat": meta["scratch_after"]["diff_stat"]})
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
