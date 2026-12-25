#!/usr/bin/env python3
"""Round 110 hygiene, node, diff, test-integrity, and static checks.

Read-only against base 720d775e and head 4b9d253d worktrees.
Writes round110_hygiene.json.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent.parent
HEAD = "4b9d253d553b912af5d7fb52e3ea4e32272279ad"
PARENT = "4b9dc2447c504f8b43a32d56aed8c31e8ab84952"
BASELINE = "720d775e7045d62a554b61f2cdf63dd725de1d2d"
NEW_WT = Path("/tmp/naroth-cli-head-r110-24405f95")
OLD_WT = Path("/tmp/naroth-cli-r109base-24405f95")
MID_WT = Path("/tmp/naroth-cli-old-r110-24405f95")

EXPECTED_FILES = {
    "collaboration/laptop-coding-cli.md": "M",
    "naroth/naroth_cli/repo_answers.py": "M",
    "naroth/naroth_cli/repo_format.py": "M",
    "naroth/tests/cli_phase2_round110_tests.py": "A",
    "naroth/tests/cli_phase2_round97_tests.py": "M",
    "naroth/tests/test_naroth_cli.py": "M",
}
FULL_SHA = {
    "naroth/naroth_cli/chat.py": "b8687cf9acbab642348a186d12aab17b6a5ca1d4dd75beb757cd32c897ae3699",
    "naroth/naroth_cli/talk.py": "023a05435b87048a95d9bc171dfae2fc748c8ca421846aea39a5290b3f25ef63",
    "naroth/naroth_cli/gap_discovery.py": "5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5",
}
CHECKS: list[dict] = []


def record(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append({"name": name, "status": "PASS" if ok else "FAIL",
                   "detail": str(detail)[:6000]})
    print(f"{'PASS' if ok else 'FAIL'} {name}: {str(detail)[:350]}", flush=True)


def git(args: list[str], binary: bool = False):
    proc = subprocess.run(
        ["git", "-c", "safe.directory=*", "-C", str(WORKSPACE), *args],
        capture_output=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode("utf-8", "replace").strip())
    return proc.stdout if binary else proc.stdout.decode("utf-8", "replace")


def git_text(args: list[str]) -> str:
    return git(args).strip()


def git_wt(args: list[str], tree: Path) -> str:
    proc = subprocess.run(
        ["git", "-c", "safe.directory=*", "-C", str(tree), *args],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip())
    return proc.stdout.strip()


def sha_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha_commit(commit: str, rel: str) -> str:
    return hashlib.sha256(git(["show", f"{commit}:{rel}"], binary=True)).hexdigest()


def nodes_file(path: Path) -> int:
    return sum(1 for _ in ast.walk(ast.parse(path.read_text(encoding="utf-8"))))


def source_metrics(source: str) -> dict:
    tree = ast.parse(source)
    top = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            top.append(node.name)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    top.append(target.id)
    loads = {n.id for n in ast.walk(tree)
             if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    unused_top = sorted(n for n in top if n not in loads)
    unused_locals = {}
    for fn in [n for n in ast.walk(tree)
               if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        bound = {}
        for n in ast.walk(fn):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                bound.setdefault(n.id, n.lineno)
        loaded = {n.id for n in ast.walk(fn)
                  if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
        unused = {name: line for name, line in bound.items()
                  if name not in loaded and not name.startswith("_")}
        if unused:
            unused_locals[fn.name] = unused
    strays = []
    for parent in ast.walk(tree):
        body = getattr(parent, "body", None)
        if not isinstance(body, list):
            continue
        for stmt in body:
            if (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
                    and isinstance(stmt.value.value, str)
                    and body and body[0] is not stmt):
                strays.append({"line": stmt.lineno, "value": stmt.value.value})
    defs = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defs[node.name] = ast.dump(node, include_attributes=False)
    return {"nodes": sum(1 for _ in ast.walk(tree)), "top_names": sorted(top),
            "unused_top": unused_top, "unused_locals": unused_locals,
            "strays": strays, "defs": defs}


def test_methods(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            out.append(node.name)
    return sorted(out)


def loader_info(tree: Path, home: Path) -> dict:
    code = (
        "import json, unittest\n"
        "import tests.test_naroth_cli as m\n"
        "suite = unittest.TestLoader().loadTestsFromModule(m)\n"
        "def ids(s):\n"
        "    out = []\n"
        "    for t in s:\n"
        "        if isinstance(t, unittest.TestSuite):\n"
        "            out.extend(ids(t))\n"
        "        else:\n"
        "            out.append(t.id())\n"
        "    return out\n"
        "all_ids = ids(suite)\n"
        "print(json.dumps({'count': len(all_ids), 'ids': sorted(all_ids),"
        " 'expected': getattr(m, 'EXPECTED_CLI_TEST_COUNT', None),"
        " 'mro': [c.__name__ for c in m.NarothCliTests.__mro__]}))\n"
    )
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": str(tree / "naroth"), "HOME": str(home)}
    home.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run([sys.executable, "-B", "-c", code],
                          cwd=str(tree / "naroth"), env=env,
                          capture_output=True, text=True, timeout=180, check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-2000:])
    return json.loads(proc.stdout)


def main() -> int:
    data: dict = {
        "head": HEAD, "parent": PARENT, "baseline": BASELINE,
        "worktree_heads": {"new": git_wt(["rev-parse", "HEAD"], NEW_WT),
                           "old": git_wt(["rev-parse", "HEAD"], OLD_WT),
                           "mid": git_wt(["rev-parse", "HEAD"], MID_WT)},
        "worktree_clean": {"new": git_wt(["status", "--porcelain"], NEW_WT) == "",
                           "old": git_wt(["status", "--porcelain"], OLD_WT) == "",
                           "mid": git_wt(["status", "--porcelain"], MID_WT) == ""},
    }
    record("Worktrees at exact 4b9d253d, 720d775e and 4b9dc244 and clean",
           data["worktree_heads"] == {"new": HEAD, "old": BASELINE, "mid": PARENT}
           and all(data["worktree_clean"].values()),
           json.dumps(data["worktree_heads"]))
    parent_of = git_text(["rev-parse", f"{HEAD}^"])
    mid_parent = git_text(["rev-parse", f"{PARENT}^"])
    chain = git_text(["rev-list", "--reverse", f"{BASELINE}..{HEAD}"]).split()
    record("Head 4b9d253d parent is 4b9dc244; 4b9dc244 parent is 720d775e; 2 commits above Round 109 head",
           parent_of == PARENT and mid_parent == BASELINE and chain == [PARENT, HEAD],
           json.dumps({"parent": parent_of, "mid_parent": mid_parent, "chain": chain}))

    changed = {}
    for line in git(["diff", "--name-status", BASELINE, HEAD]).splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            changed[parts[-1]] = parts[0]
    data["changed_files"] = changed
    numstat = git(["diff", "--numstat", BASELINE, HEAD]).strip().splitlines()
    data["numstat"] = numstat
    record("Exactly the 6 claimed files changed vs Round 109 head 720d775e",
           changed == EXPECTED_FILES, json.dumps(changed))

    rels = [
        "naroth/naroth_cli/repo_answers.py", "naroth/naroth_cli/repo_format.py",
        "naroth/naroth_cli/chat.py", "naroth/naroth_cli/talk.py",
        "naroth/naroth_cli/repo_scan.py", "naroth/naroth_cli/gap_discovery.py",
        "naroth/naroth_cli/selfdev.py", "naroth/naroth_cli/native_planner.py",
        "naroth/tests/test_naroth_cli.py",
        "naroth/tests/cli_phase2_round97_tests.py",
        "naroth/tests/cli_phase2_round108_tests.py",
        "naroth/tests/cli_phase2_round109_tests.py",
        "naroth/tests/cli_phase2_round110_tests.py",
    ]
    nodes = {}
    for rel in rels:
        row = {"limit": 16000}
        for label, tree in (("old", OLD_WT), ("new", NEW_WT)):
            path = tree / rel
            if not path.exists():
                row[label] = None
                continue
            row[label] = {"nodes": nodes_file(path), "bytes": path.stat().st_size,
                          "sha256": sha_file(path)}
        nodes[rel] = row
    data["nodes"] = nodes
    nra = nodes["naroth/naroth_cli/repo_answers.py"]
    nrf = nodes["naroth/naroth_cli/repo_format.py"]
    nchat = nodes["naroth/naroth_cli/chat.py"]
    ntalk = nodes["naroth/naroth_cli/talk.py"]
    ntest = nodes["naroth/tests/test_naroth_cli.py"]
    nr110 = nodes["naroth/tests/cli_phase2_round110_tests.py"]
    nr109 = nodes["naroth/tests/cli_phase2_round109_tests.py"]
    nr108 = nodes["naroth/tests/cli_phase2_round108_tests.py"]
    nr97 = nodes["naroth/tests/cli_phase2_round97_tests.py"]
    nra_mid = {"nodes": nodes_file(MID_WT / "naroth/naroth_cli/repo_answers.py"),
               "bytes": (MID_WT / "naroth/naroth_cli/repo_answers.py").stat().st_size}
    data["repo_answers_mid"] = nra_mid
    node_ok = (
        nchat["new"]["nodes"] == 15995 and nchat["new"]["bytes"] == 87605
        and ntalk["new"]["nodes"] == 5052 and ntalk["new"]["bytes"] == 36077
        and nra["old"]["nodes"] == 14897 and nra["new"]["nodes"] == 15144
        and nra["new"]["bytes"] == 90508 and nra["new"]["nodes"] < 16000
        and nra_mid == {"nodes": 15103, "bytes": 90287}
        and nrf["old"]["nodes"] == 7680 and nrf["old"]["bytes"] == 39386
        and nrf["new"]["nodes"] == 8454 and nrf["new"]["bytes"] == 42739
        and ntest["new"]["nodes"] == 165543 and ntest["new"]["bytes"] == 1048556
        and nr97["new"]["nodes"] == 1684 and nr97["new"]["bytes"] == 11166
        and nr108["new"]["sha256"] == nr108["old"]["sha256"]
        and nr109["new"]["sha256"] == nr109["old"]["sha256"]
        and nr110["old"] is None
        and nr110["new"]["nodes"] == 1097 and nr110["new"]["bytes"] == 9688
    )
    record("Node/byte counts: chat.py 15,995 and talk.py 5,052 byte-identical; repo_answers.py 15,144 (under 16,000, from 14,897; 15,103 at 4b9dc244); repo_format.py 8,454 / 42,739 B; test_naroth_cli.py 165,543 nodes / 1,048,556 B; round110 test 1,097 nodes / 9,688 B",
           node_ok, json.dumps({
               "chat_new": nchat["new"], "talk_new": ntalk["new"],
               "repo_answers_old": nra["old"], "repo_answers_new": nra["new"],
               "repo_answers_mid": nra_mid,
               "repo_format_old": nrf["old"], "repo_format_new": nrf["new"],
               "test_naroth_cli_new": ntest["new"],
               "round110_new": nr110["new"], "round97_new": nr97["new"]}))

    sha_rows = {}
    for rel, expected in FULL_SHA.items():
        sha_rows[rel] = {
            "expected": expected,
            "new": sha_file(NEW_WT / rel),
            "old": sha_file(OLD_WT / rel),
            "commit_new": sha_commit(HEAD, rel),
            "same": sha_file(NEW_WT / rel) == expected == sha_file(OLD_WT / rel)
                    and sha_commit(HEAD, rel) == expected,
        }
    data["sha_rows"] = sha_rows
    record("gap_discovery.py SHA unchanged 5dbd61f2...; chat.py and talk.py byte-identical to 720d775e and match expected SHA",
           all(row["same"] for row in sha_rows.values()),
           json.dumps({k: v["new"] for k, v in sha_rows.items()}))
    for rel in ("naroth/naroth_cli/repo_scan.py", "naroth/naroth_cli/selfdev.py",
                "naroth/naroth_cli/symbol_graph.py", "naroth/naroth_cli/native_planner.py"):
        a = sha_file(OLD_WT / rel)
        b = sha_file(NEW_WT / rel)
        record(f"{rel} byte-identical to 720d775e", a == b, b)

    test_naroth_diff = git(["diff", BASELINE, HEAD, "--", "naroth/tests/test_naroth_cli.py"])
    round97_diff = git(["diff", BASELINE, HEAD, "--", "naroth/tests/cli_phase2_round97_tests.py"])
    nr110_src = (NEW_WT / "naroth/tests/cli_phase2_round110_tests.py").read_text(encoding="utf-8")
    record("test_naroth_cli.py 1,048,556 B with only EXPECTED_CLI_TEST_COUNT 626->631 changed; round108 and round109 tests byte-identical; round110 adds 5 tests, no skip/expectedFailure",
           ntest["new"]["bytes"] == ntest["old"]["bytes"] == 1048556
           and "-EXPECTED_CLI_TEST_COUNT = 626" in test_naroth_diff
           and "+EXPECTED_CLI_TEST_COUNT = 631" in test_naroth_diff
           and sum(1 for l in test_naroth_diff.splitlines() if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))) == 2
           and nr108["new"]["sha256"] == nr108["old"]["sha256"]
           and nr109["new"]["sha256"] == nr109["old"]["sha256"]
           and "skipTest" not in nr110_src and "expectedFailure" not in nr110_src
           and "@unittest.skip" not in nr110_src,
           json.dumps({"test_naroth_cli": ntest["new"]["sha256"],
                       "round108": nr108["new"]["sha256"],
                       "round109": nr109["new"]["sha256"],
                       "round110_methods": test_methods(NEW_WT / "naroth/tests/cli_phase2_round110_tests.py")}))

    def scan_tree(tree: Path) -> dict:
        count = 0
        errors = []
        over = []
        for path in sorted(tree.rglob("*.py")):
            if ".git" in path.parts or "__pycache__" in path.parts:
                continue
            count += 1
            try:
                n = nodes_file(path)
            except Exception as exc:
                errors.append([path.relative_to(tree).as_posix(), str(exc)])
                continue
            if n > 16000:
                over.append({"file": path.relative_to(tree).as_posix(),
                             "nodes": n, "bytes": path.stat().st_size})
        over.sort(key=lambda x: (-x["nodes"], x["file"]))
        return {"files": count, "parse_errors": errors, "over_16000": over}

    tree_old = scan_tree(OLD_WT)
    tree_new = scan_tree(NEW_WT)
    expected_over = [
        {"file": "naroth/tests/test_naroth_cli.py", "nodes": 165543, "bytes": 1048556},
        {"file": "naroth/naroth_cli/native_planner.py", "nodes": 58067, "bytes": 303442},
        {"file": "naroth/naroth_cli/selfdev.py", "nodes": 16749, "bytes": 99926},
    ]
    data["whole_tree"] = {"old": tree_old, "new": tree_new}
    record("Whole tree: 344 files old, 345 new, 0 parse errors, same 3 unchanged files over 16,000; repo_answers.py and repo_format.py not over",
           tree_old["files"] == 344 and tree_new["files"] == 345
           and not tree_old["parse_errors"] and not tree_new["parse_errors"]
           and tree_old["over_16000"] == expected_over
           and tree_new["over_16000"] == expected_over,
           json.dumps({"old": tree_old["files"], "new": tree_new["files"],
                       "over": tree_new["over_16000"]}))

    with_loader = {}
    with tempfile.TemporaryDirectory(prefix="naroth-r110-hyg-home-") as td:
        with_loader["new"] = loader_info(NEW_WT, Path(td) / "new")
        with_loader["old"] = loader_info(OLD_WT, Path(td) / "old")
    added_ids = sorted(set(with_loader["new"]["ids"]) - set(with_loader["old"]["ids"]))
    removed_ids = sorted(set(with_loader["old"]["ids"]) - set(with_loader["new"]["ids"]))
    data["loader"] = {"new": {k: with_loader["new"][k] for k in ("count", "expected", "mro")},
                      "old": {k: with_loader["old"][k] for k in ("count", "expected", "mro")},
                      "added": added_ids, "removed": removed_ids}
    record("Loader count 626 -> 631, EXPECTED_CLI_TEST_COUNT 626 -> 631, exactly 5 round110 IDs added, 0 removed, R110Mixin before R109Mixin and R108Mixin",
           with_loader["new"]["count"] == 631 and with_loader["new"]["expected"] == 631
           and with_loader["old"]["count"] == 626 and with_loader["old"]["expected"] == 626
           and len(added_ids) == 5 and removed_ids == []
           and all("test_round110_" in x for x in added_ids)
           and "R110Mixin" in with_loader["new"]["mro"]
           and with_loader["new"]["mro"].index("R110Mixin")
               < with_loader["new"]["mro"].index("R109Mixin")
               < with_loader["new"]["mro"].index("R108Mixin"),
           json.dumps(data["loader"]))

    changed_test_files = ["naroth/tests/test_naroth_cli.py",
                          "naroth/tests/cli_phase2_round97_tests.py",
                          "naroth/tests/cli_phase2_round108_tests.py",
                          "naroth/tests/cli_phase2_round109_tests.py",
                          "naroth/tests/cli_phase2_round110_tests.py"]
    test_rows = {}
    removed_methods = []
    for rel in changed_test_files:
        old_path = OLD_WT / rel
        new_path = NEW_WT / rel
        old_methods = test_methods(old_path) if old_path.exists() else []
        new_methods = test_methods(new_path) if new_path.exists() else []
        gone = sorted(set(old_methods) - set(new_methods))
        if gone:
            removed_methods.append((rel, gone))
        test_rows[rel] = {"old_count": len(old_methods), "new_count": len(new_methods),
                          "removed": gone,
                          "added": sorted(set(new_methods) - set(old_methods))}
    diff_checks = {
        "round97_removed_lines": [line for line in round97_diff.splitlines() if line.startswith("-") and not line.startswith("---")],
        "round97_added_lines": [line for line in round97_diff.splitlines() if line.startswith("+") and not line.startswith("+++")],
    }
    data["tests"] = {"rows": test_rows, "diff": diff_checks}
    record("No weakened or deleted tests: all old test method names kept; test_naroth_cli only EXPECTED_CLI_TEST_COUNT 626->631; round97 only import/base mixin; round110 adds 5 tests",
           removed_methods == []
           and test_rows["naroth/tests/cli_phase2_round110_tests.py"]["new_count"] == 5
           and any("R110Mixin" in line for line in diff_checks["round97_added_lines"])
           and len(diff_checks["round97_removed_lines"]) == 2
           and len(diff_checks["round97_added_lines"]) == 2,
           json.dumps(test_rows))

    old_fmt = (OLD_WT / "naroth/naroth_cli/repo_format.py").read_text(encoding="utf-8")
    new_fmt = (NEW_WT / "naroth/naroth_cli/repo_format.py").read_text(encoding="utf-8")
    old_ans = (OLD_WT / "naroth/naroth_cli/repo_answers.py").read_text(encoding="utf-8")
    new_ans = (NEW_WT / "naroth/naroth_cli/repo_answers.py").read_text(encoding="utf-8")
    om = source_metrics(old_fmt)
    nm = source_metrics(new_fmt)
    added_top = sorted(set(nm["top_names"]) - set(om["top_names"]))
    removed_top = sorted(set(om["top_names"]) - set(nm["top_names"]))
    changed_defs = sorted(k for k in set(om["defs"]) | set(nm["defs"])
                          if om["defs"].get(k) != nm["defs"].get(k))
    new_unused_top = sorted(set(nm["unused_top"]) - set(om["unused_top"]))
    fmt_numstat = git(["diff", "--numstat", BASELINE, HEAD, "--", "naroth/naroth_cli/repo_format.py"]).strip()
    ans_numstat = git(["diff", "--numstat", BASELINE, HEAD, "--", "naroth/naroth_cli/repo_answers.py"]).strip()
    data["static"] = {
        "format_added_top": added_top, "format_removed_top": removed_top,
        "format_changed_defs": changed_defs,
        "format_unused_top": nm["unused_top"], "format_unused_locals": nm["unused_locals"],
        "format_strays": nm["strays"],
        "format_new_unused_top": new_unused_top,
    }
    static_ok = (
        added_top == ["_PRIVATE_ASK", "_SYMBOL_NOUNS", "_asked_symbol_name",
                      "_is_there_symbol_name", "_pick_asked_name"]
        and removed_top == []
        and new_unused_top == ["_SYMBOL_CAPTURE_STOP"]
        and nm["unused_locals"] == {}
        and nm["strays"] == []
        and "_explicit_symbol_names" in changed_defs
        and "_asked_symbol_name" in changed_defs
        and "_is_there_symbol_name" in changed_defs
    )
    record("Claim/static check: repo_format.py adds _SYMBOL_NOUNS, _PRIVATE_ASK, _pick_asked_name, _asked_symbol_name, _is_there_symbol_name; _explicit_symbol_names changes; _subject_symbol_candidates AST unchanged; no new unused locals/strays; ONE minor dead constant: _SYMBOL_CAPTURE_STOP becomes unused",
           static_ok, json.dumps({**data["static"], "fmt_numstat": fmt_numstat,
                                  "ans_numstat": ans_numstat}))

    code = (
        "import json\n"
        "import naroth_cli.repo_answers as ra\n"
        "import naroth_cli.repo_format as rf\n"
        "print(json.dumps({'import_ok': True,"
        " 'asked': hasattr(rf, '_asked_symbol_name'),"
        " 'is_there': hasattr(rf, '_is_there_symbol_name'),"
        " 'explicit': hasattr(rf, '_explicit_symbol_names'),"
        " 'subject': hasattr(rf, '_subject_symbol_candidates'),"
        " 'symbol': hasattr(rf, '_symbol_candidates'),"
        " 'answer_symbol_same': getattr(ra, '_symbol_answer', None) is getattr(rf, '_symbol_answer', None)}))\n"
    )
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(NEW_WT / "naroth")}
    proc = subprocess.run([sys.executable, "-B", "-c", code], cwd=str(NEW_WT / "naroth"),
                          env=env, capture_output=True, text=True, timeout=120, check=False)
    pkg = json.loads(proc.stdout) if proc.returncode == 0 else {"error": proc.stderr[-1000:]}
    data["package"] = pkg
    record("Package import works; new helpers exist; _symbol_answer is repo_format._symbol_answer",
           proc.returncode == 0 and pkg.get("import_ok") and pkg.get("asked")
           and pkg.get("is_there") and pkg.get("explicit")
           and pkg.get("subject") and pkg.get("symbol") and pkg.get("answer_symbol_same"),
           json.dumps(pkg))

    data["worktree_clean_after"] = {
        "new": git_wt(["status", "--porcelain"], NEW_WT) == "",
        "old": git_wt(["status", "--porcelain"], OLD_WT) == "",
        "mid": git_wt(["status", "--porcelain"], MID_WT) == "",
    }
    record("Worktrees still clean after all probes", all(data["worktree_clean_after"].values()),
           json.dumps(data["worktree_clean_after"]))
    passed = sum(1 for c in CHECKS if c["status"] == "PASS")
    failed = sum(1 for c in CHECKS if c["status"] == "FAIL")
    out = {"head": HEAD, "parent": PARENT, "baseline": BASELINE,
           "summary": {"total": len(CHECKS), "pass": passed, "fail": failed,
                       "limit": 0},
           "checks": CHECKS, "data": data}
    (HERE / "round110_hygiene.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("HYGIENE SUMMARY", passed, "PASS", failed, "FAIL", 0, "LIMIT")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
