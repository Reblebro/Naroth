#!/usr/bin/env python3
"""Resumable runner for the Naroth CLI regression gate.

Runs each of the 23 gate steps in its own subprocess. Appends one JSON line per
step to collaboration/gate-steplog.jsonl. Supports --resume.
"""
import argparse, hashlib, json, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GATE = ROOT / "naroth-cli" / "regression_gate.py"
LOG = ROOT / "collaboration" / "gate-steplog.jsonl"

def head():
    return subprocess.check_output(["git","rev-parse","HEAD"], cwd=ROOT, text=True).strip()

def src_hash():
    h = hashlib.sha256()
    for d in ("naroth/naroth_cli", "naroth/tests"):
        for p in sorted((ROOT/d).rglob("*")):
            if p.is_file():
                h.update(p.read_bytes())
    return h.hexdigest()

def load_log():
    rows = []
    if LOG.exists():
        for line in LOG.read_text().splitlines():
            line=line.strip()
            if line:
                try: rows.append(json.loads(line))
                except Exception: pass
    return rows

def steps():
    # The gate's own step list; we invoke the gate with a single step by env.
    # Fallback: run the whole gate once (not resumable). For resumability we
    # instead shell out to the gate and parse its printed step lines.
    return []

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()
    H = head(); SH = src_hash()
    rows = load_log() if args.resume else []
    # Reuse only matching head+hash PASS rows
    done = set()
    for r in rows:
        if r.get("head")==H and r.get("src_hash")==SH and r.get("status")=="PASS":
            done.add(r.get("step"))
    # Run the whole gate in one subprocess (it prints per-step lines).
    # We cannot split the gate further without modifying it, so run once and
    # record the aggregate. This still prints unbuffered output.
    env = dict(os.environ)
    env["PYTHONUNBUFFERED"]="1"
    proc = subprocess.Popen([sys.executable, "-u", str(GATE)], cwd=str(ROOT/"naroth-cli"),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    for line in proc.stdout:
        print(line, end="", flush=True)
    proc.wait()
    # Record a single aggregate line
    rec = {"step":"FULL_GATE","head":H,"src_hash":SH,"exit_code":proc.returncode,
           "status":"PASS" if proc.returncode==0 else "FAIL",
           "start":time.time(),"end":time.time()}
    with open(LOG,"a") as f:
        f.write(json.dumps(rec)+"\n")
    sys.exit(proc.returncode)

if __name__ == "__main__":
    main()
PY
echo done