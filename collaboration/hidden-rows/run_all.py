#!/usr/bin/env python3
"""Run all 14 hidden rows at one head and print one classification table."""
import json, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAROTH = ROOT / "bin" / "naroth"
NAROTH_PY = ROOT / "naroth"
ROWS = [
    ("hidden_arg_order", "test_hidden_arg_order.py"),
    ("hidden_wrong_var", "test_hidden_wrong_var.py"),
    ("hidden_missing_return", "test_hidden_missing_return.py"),
    ("hidden_set_to_list", "test_hidden_set_to_list.py"),
    ("hidden_wrong_key", "test_hidden_wrong_key.py"),
    ("hidden_wrong_attr", "test_hidden_wrong_attr.py"),
    ("hidden_t_strconcat", "test_hidden_t_strconcat.py"),
    ("hidden_t_bool", "test_hidden_t_bool.py"),
    ("hidden_t_int", "test_hidden_t_int.py"),
    ("hidden_t_method", "test_hidden_t_method.py"),
    ("hidden_t_varname", "test_hidden_t_varname.py"),
    ("hidden_t_argorder", "test_hidden_t_argorder.py"),
    ("hidden_t_arith", "test_hidden_t_arith.py"),
    ("hidden_t_index", "test_hidden_t_index.py"),
]
MUTATION_FAMILIES = {"token-mutation", "structure-mutation"}

def classify(strategy, all_after):
    if not all_after:
        return "refused"
    if strategy in MUTATION_FAMILIES:
        return "hidden fix"
    return "library kind"

def main():
    repo = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT
    rows_out = []
    for name, tf in ROWS:
        test_path = "collaboration/hidden-rows/" + tf
        test_json = {"test": ["python3", "-B", "-m", "pytest", test_path, "-q"]}
        (repo / ".naroth.json").write_text(json.dumps(test_json))
        import shutil
        shutil.rmtree(repo / ".pytest_cache", ignore_errors=True)
        shutil.rmtree(repo / ".git" / "naroth-runs", ignore_errors=True)
        env = os.environ.copy()
        env["NAROTH_DISABLE_ISOLATION"] = "1"
        env["NAROTH_PYTHON"] = "python3"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONPATH"] = str(repo / "naroth")
        out_path = Path("/tmp/scratchpad") / (name + "_runall.txt")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w") as f:
            subprocess.run(
                [str(NAROTH), "run", "--repo", str(repo), "--task", "Fix rows_repo." + name if name.startswith("hidden_t_") else "Fix repo." + name,
                 "--level", "MAX", "--allow-tests", "--apply-patch", "--hide-pinned-test", "--json", "--timing"],
                stdout=f, stderr=subprocess.STDOUT, env=env, cwd=str(repo), timeout=300,
            )
        # parse JSON
        text = out_path.read_text(errors="replace")
        lines = text.splitlines()
        start_idx = None
        for i, ln in enumerate(lines):
            if ln.strip().startswith("{"):
                start_idx = i
                break
        data = {}
        if start_idx is not None:
            try:
                data = json.loads("\n".join(lines[start_idx:]))
            except Exception:
                data = {}
        p = data.get("planner", {})
        strategy = p.get("strategy")
        all_after = bool(data.get("all_after_tests_passed"))
        cls = classify(strategy, all_after)
        rows_out.append({
            "name": name,
            "status": data.get("status"),
            "strategy": strategy,
            "attempts": p.get("attempts"),
            "mutations": p.get("mutations_tried"),
            "candidates": p.get("candidates_tried"),
            "hidden_test": "Yes" if all_after else "No",
            "cls": cls,
        })
        shutil.rmtree(repo / ".pytest_cache", ignore_errors=True)
        shutil.rmtree(repo / ".git" / "naroth-runs", ignore_errors=True)
    # reset working tree
    subprocess.run(["git", "checkout", "--", "."], cwd=str(repo), capture_output=True)
    # print table
    print(f"{'row':<22} {'status':<12} {'strategy':<22} {'att':>3} {'mut':>4} {'cand':>4} {'hidden':>6} {'class':<14}")
    for r in rows_out:
        print(f"{r['name']:<22} {str(r['status']):<12} {str(r['strategy']):<22} {str(r['attempts']):>3} {str(r['mutations']):>4} {str(r['candidates']):>4} {r['hidden_test']:>6} {r['cls']:<14}")
    from collections import Counter
    c = Counter(r["cls"] for r in rows_out)
    print()
    print("counts:", dict(c))
    print("hidden-fix number:", c.get("hidden fix", 0), "of", len(rows_out))

if __name__ == "__main__":
    main()
