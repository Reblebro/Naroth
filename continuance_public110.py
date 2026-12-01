"""Public diagnostic only: Linux filenames which are not valid UTF-8.
Run against exact source in a disposable directory; no repair supplied.
"""
import argparse, hashlib, json, os, subprocess, tempfile
from pathlib import Path
import waypoints

def observe():
    with tempfile.TemporaryDirectory(prefix="naroth-public-index-") as tmp:
        root = Path(tmp)/"source"
        root.mkdir()
        db = Path(tmp)/"index.sqlite"
        (root/"ordinary.py").write_text("ordinary_marker = 42\n", encoding="utf-8")
        baseline = waypoints.index(db, root)
        assert baseline["changed"] == 1
        assert waypoints.search(db, root, "ordinary_marker")[0]["path"] == "ordinary.py"
        bad = os.fsencode(root) + b"/legacy-\xff.py"
        with open(bad, "wb") as f:
            f.write(b"legacy_marker = 1\n")
        (root/"ordinary.py").write_text("fresh_marker = 43\n", encoding="utf-8")
        try:
            result = waypoints.index(db, root)
            observed = dict(scan_completed=True, fresh_visible=bool(waypoints.search(db,root,"fresh_marker")),
                            skipped=result["skipped_unreadable_or_large"])
        except (UnicodeError, ValueError, OSError) as exc:
            observed = dict(scan_completed=False, error=type(exc).__name__,
                            fresh_visible=bool(waypoints.search(db,root,"fresh_marker")))
        return dict(control_passed=True, observed=observed,
                    expected=dict(scan_completed=True,fresh_visible=True),
                    passed=observed["scan_completed"] and observed["fresh_visible"])
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--expect", choices=("baseline-failure","repaired"), required=True)
    a=p.parse_args()
    result=observe()
    print("PUBLIC_INDEX_DIAGNOSTIC "+json.dumps(result,sort_keys=True),flush=True)
    if result["passed"] != (a.expect=="repaired"):
        raise SystemExit(1)
