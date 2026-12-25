#!/usr/bin/env python3
"""Round 111 hygiene, node, diff, test-integrity, and static checks.

Read-only against old 4b9d253d and new d661805e worktrees.
Writes round111_hygiene.json.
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
HEAD = "d661805e2150fad74bde92005169dfcef857aa1a"
PARENT = "4b9d253d553b912af5d7fb52e3ea4e32272279ad"
BASELINE = "720d775e7045d62a554b61f2cdf63dd725de1d2d"
MID = "4b9dc2447c504f8b43a32d56aed8c31e8ab84952"
NEW_WT = Path("/tmp/naroth-cli-head-r111-24405f95")
OLD_WT = Path("/tmp/naroth-cli-head-r110-24405f95")
BASE_WT = Path("/tmp/naroth-cli-r109base-24405f95")

EXPECTED_FILES = {
    "collaboration/laptop-coding-cli.md": "M",
    "naroth/naroth_cli/repo_answers.py": "M",
    "naroth/naroth_cli/repo_format.py": "M",
    "naroth/tests/cli_phase2_round111_tests.py": "A",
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
    return {"nodes": sum(1 for _ in ast.walk(tree)), "top_names": sorted(top),
            "unused_top": unused_top}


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
                          capture_output=True, text=True, timeout=240, check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-2000:])
    return json.loads(proc.stdout)


def main() -> int:
    data: dict = {
        "head": HEAD, "parent": PARENT, "baseline": BASELINE,
        "worktree_heads": {"new": git_wt(["rev-parse", "HEAD"], NEW_WT),
                           "old": git_wt(["rev-parse", "HEAD"], OLD_WT),
                           "base": git_wt(["rev-parse", "HEAD"], BASE_WT)},
        "worktree_clean": {"new": git_wt(["status", "--porcelain"], NEW_WT) == "",
                           "old": git_wt(["status", "--porcelain"], OLD_WT) == "",
                           "base": git_wt(["status", "--porcelain"], BASE_WT) == ""},
    }
    record("Worktrees at exact d661805e, 4b9d253d and 720d775e and clean",
           data["worktree_heads"] == {"new": HEAD, "old": PARENT, "base": BASELINE}
           and all(data["worktree_clean"].values()),
           json.dumps(data["worktree_heads"]))
    parent_of = git_text(["rev-parse", f"{HEAD}^"])
    mid_parent = git_text(["rev-parse", f"{PARENT}^"])
    chain = git_text(["rev-list", "--reverse", f"{BASELINE}..{HEAD}"]).split()
    record("Head d661805e parent is 4b9d253d; 4b9d253d parent is 4b9dc244; three commits above Round 109 head",
           parent_of == PARENT and mid_parent == MID
           and chain == [MID, PARENT, HEAD],
           json.dumps({"parent": parent_of, "mid_parent": mid_parent, "chain": chain}))

    changed = {}
    for line in git(["diff", "--name-status", PARENT, HEAD]).splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            changed[parts[-1]] = parts[0]
    data["changed_files"] = changed
    data["numstat"] = git(["diff", "--numstat", PARENT, HEAD]).strip().splitlines()
    record("Exactly the 6 claimed files changed vs Round 110 head 4b9d253d",
           changed == EXPECTED_FILES, json.dumps(changed))

    rels = [
        "naroth/naroth_cli/repo_answers.py", "naroth/naroth_cli/repo_format.py",
        "naroth/naroth_cli/chat.py", "naroth/naroth_cli/talk.py",
        "naroth/naroth_cli/repo_scan.py", "naroth/naroth_cli/symbol_graph.py",
        "naroth/naroth_cli/selfdev.py", "naroth/naroth_cli/native_planner.py",
        "naroth/tests/test_naroth_cli.py",
        "naroth/tests/cli_phase2_round97_tests.py",
        "naroth/tests/cli_phase2_round108_tests.py",
        "naroth/tests/cli_phase2_round109_tests.py",
        "naroth/tests/cli_phase2_round110_tests.py",
        "naroth/tests/cli_phase2_round111_tests.py",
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
    nr111 = nodes["naroth/tests/cli_phase2_round111_tests.py"]
    nr110 = nodes["naroth/tests/cli_phase2_round110_tests.py"]
    nr97 = nodes["naroth/tests/cli_phase2_round97_tests.py"]
    node_ok = (
        nchat["new"]["nodes"] == 15995 and nchat["new"]["bytes"] == 87605
        and ntalk["new"]["nodes"] == 5052 and ntalk["new"]["bytes"] == 36077
        and nra["old"]["nodes"] == 15144 and nra["new"]["nodes"] == 15264
        and nra["new"]["bytes"] == 91578 and nra["new"]["nodes"] < 16000
        and nra["new"]["nodes"] - nra["old"]["nodes"] == 120
        and nrf["old"]["nodes"] == 8454 and nrf["old"]["bytes"] == 42739
        and nrf["new"]["nodes"] == 8755 and nrf["new"]["bytes"] == 44278
        and nrf["new"]["nodes"] - nrf["old"]["nodes"] == 301
        and ntest["new"]["nodes"] == 165543 and ntest["new"]["bytes"] == 1048556
        and nr97["new"]["nodes"] == 1684 and nr97["new"]["bytes"] == 11179
        and nr110["new"]["sha256"] == nr110["old"]["sha256"]
        and nr111["old"] is None
        and nr111["new"]["nodes"] == 827 and nr111["new"]["bytes"] == 6492
    )
    record("Node/byte counts: chat.py 15,995 and talk.py 5,052 byte-identical; repo_answers.py 15,264 (<16,000, from 15,144); repo_format.py 8,755; test_naroth_cli.py 165,543 nodes / 1,048,556 B; round111 test 827 nodes / 6,492 B",
           node_ok, json.dumps({
               "chat_new": nchat["new"], "talk_new": ntalk["new"],
               "repo_answers_old": nra["old"], "repo_answers_new": nra["new"],
               "repo_format_old": nrf["old"], "repo_format_new": nrf["new"],
               "test_naroth_cli_new": ntest["new"],
               "round111_new": nr111["new"], "round97_new": nr97["new"]}))

    sha_rows = {}
    for rel, expected in FULL_SHA.items():
        sha_rows[rel] = {
            "expected": expected,
            "new": sha_file(NEW_WT / rel),
            "old": sha_file(OLD_WT / rel),
            "base": sha_file(BASE_WT / rel),
            "commit_new": sha_commit(HEAD, rel),
            "same": sha_file(NEW_WT / rel) == expected == sha_file(OLD_WT / rel)
                    == sha_file(BASE_WT / rel) and sha_commit(HEAD, rel) == expected,
        }
    data["sha_rows"] = sha_rows
    record("gap_discovery.py SHA unchanged 5dbd61f2...; chat.py and talk.py byte-identical to 720d775e/4b9d253d and match expected SHA",
           all(row["same"] for row in sha_rows.values()),
           json.dumps({k: v["new"] for k, v in sha_rows.items()}))
    same_others = {}
    for rel in ("naroth/naroth_cli/repo_scan.py", "naroth/naroth_cli/selfdev.py",
                "naroth/naroth_cli/symbol_graph.py", "naroth/naroth_cli/native_planner.py"):
        a = sha_file(BASE_WT / rel)
        b = sha_file(OLD_WT / rel)
        c = sha_file(NEW_WT / rel)
        same_others[rel] = a == b == c
    data["same_others"] = same_others
    record("repo_scan, selfdev, symbol_graph, native_planner byte-identical to 720d775e and 4b9d253d",
           all(same_others.values()), json.dumps(same_others))

    test_naroth_diff = git(["diff", PARENT, HEAD, "--", "naroth/tests/test_naroth_cli.py"])
    round97_diff = git(["diff", PARENT, HEAD, "--", "naroth/tests/cli_phase2_round97_tests.py"])
    nr111_src = (NEW_WT / "naroth/tests/cli_phase2_round111_tests.py").read_text(encoding="utf-8")
    nr111_methods = test_methods(NEW_WT / "naroth/tests/cli_phase2_round111_tests.py")
    record("test_naroth_cli.py only EXPECTED_CLI_TEST_COUNT 631->635; round108/109/110 tests byte-identical; round111 adds 4 tests, no skip/expectedFailure; round97 only import base mixin",
           ntest["new"]["bytes"] == ntest["old"]["bytes"] == 1048556
           and "-EXPECTED_CLI_TEST_COUNT = 631" in test_naroth_diff
           and "+EXPECTED_CLI_TEST_COUNT = 635" in test_naroth_diff
           and sum(1 for l in test_naroth_diff.splitlines() if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))) == 2
           and nodes["naroth/tests/cli_phase2_round108_tests.py"]["new"]["sha256"] == nodes["naroth/tests/cli_phase2_round108_tests.py"]["old"]["sha256"]
           and nodes["naroth/tests/cli_phase2_round109_tests.py"]["new"]["sha256"] == nodes["naroth/tests/cli_phase2_round109_tests.py"]["old"]["sha256"]
           and nr110["new"]["sha256"] == nr110["old"]["sha256"]
           and "skipTest" not in nr111_src and "expectedFailure" not in nr111_src
           and "@unittest.skip" not in nr111_src
           and len(nr111_methods) == 4
           and "-from tests.cli_phase2_round110_tests import R110Mixin" in round97_diff
           and "+from tests.cli_phase2_round111_tests import R111Mixin as R110Mixin" in round97_diff
           and sum(1 for l in round97_diff.splitlines() if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))) == 2,
           json.dumps({"test_naroth_cli": ntest["new"]["sha256"],
                       "round111_methods": nr111_methods,
                       "round97_diff_lines": [l for l in round97_diff.splitlines() if l.startswith(("+", "-"))]}))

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
    record("Whole tree: 345 files old, 346 new, 0 parse errors, same 3 unchanged files over 16,000; repo_answers.py and repo_format.py not over",
           tree_old["files"] == 345 and tree_new["files"] == 346
           and not tree_old["parse_errors"] and not tree_new["parse_errors"]
           and tree_old["over_16000"] == expected_over
           and tree_new["over_16000"] == expected_over,
           json.dumps({"old": tree_old["files"], "new": tree_new["files"],
                       "over": tree_new["over_16000"]}))

    with_loader = {}
    with tempfile.TemporaryDirectory(prefix="naroth-r111-hyg-home-") as td:
        with_loader["new"] = loader_info(NEW_WT, Path(td) / "new")
        with_loader["old"] = loader_info(OLD_WT, Path(td) / "old")
    added_ids = sorted(set(with_loader["new"]["ids"]) - set(with_loader["old"]["ids"]))
    removed_ids = sorted(set(with_loader["old"]["ids"]) - set(with_loader["new"]["ids"]))
    data["loader"] = {"new": {k: with_loader["new"][k] for k in ("count", "expected", "mro")},
                      "old": {k: with_loader["old"][k] for k in ("count", "expected", "mro")},
                      "added": added_ids, "removed": removed_ids}
    record("Loader count 631 -> 635, EXPECTED_CLI_TEST_COUNT 631 -> 635, exactly 4 round111 IDs added, 0 removed, R111Mixin before R110Mixin",
           with_loader["new"]["count"] == 635 and with_loader["new"]["expected"] == 635
           and with_loader["old"]["count"] == 631 and with_loader["old"]["expected"] == 631
           and len(added_ids) == 4 and removed_ids == []
           and all("test_round111_" in x for x in added_ids)
           and "R111Mixin" in with_loader["new"]["mro"]
           and with_loader["new"]["mro"].index("R111Mixin")
               < with_loader["new"]["mro"].index("R110Mixin")
               < with_loader["new"]["mro"].index("R109Mixin"),
           json.dumps(data["loader"]))

    changed_test_files = ["naroth/tests/test_naroth_cli.py",
                          "naroth/tests/cli_phase2_round97_tests.py",
                          "naroth/tests/cli_phase2_round108_tests.py",
                          "naroth/tests/cli_phase2_round109_tests.py",
                          "naroth/tests/cli_phase2_round110_tests.py",
                          "naroth/tests/cli_phase2_round111_tests.py"]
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
    data["tests"] = test_rows
    record("No weakened or deleted tests: all old test method names kept; round111 adds 4 tests",
           removed_methods == [] and test_rows["naroth/tests/cli_phase2_round111_tests.py"]["new_count"] == 4,
           json.dumps(test_rows))

    old_fmt = (OLD_WT / "naroth/naroth_cli/repo_format.py").read_text(encoding="utf-8")
    new_fmt = (NEW_WT / "naroth/naroth_cli/repo_format.py").read_text(encoding="utf-8")
    om = source_metrics(old_fmt)
    nm = source_metrics(new_fmt)
    added_top = sorted(set(nm["top_names"]) - set(om["top_names"]))
    removed_top = sorted(set(om["top_names"]) - set(nm["top_names"]))
    new_unused_top = sorted(set(nm["unused_top"]) - set(om["unused_top"]))
    data["static"] = {
        "format_added_top": added_top, "format_removed_top": removed_top,
        "format_unused_top": nm["unused_top"], "format_new_unused_top": new_unused_top,
    }
    record("Static check: repo_format.py adds the generic noun/pronoun sets, _ASK_REST_PATTERNS and _asked_generic_noun; no removed top-level names; unused top-level names reported",
           removed_top == []
           and set(added_top) == {"_GENERIC_ASK_NOUNS", "_GENERIC_ASK_PRONOUNS",
                                  "_ARTICLE_NOUN_ASKS", "_ASK_REST_PATTERNS",
                                  "_asked_generic_noun"},
           json.dumps({**data["static"],
                       "fmt_numstat": git(["diff", "--numstat", PARENT, HEAD, "--", "naroth/naroth_cli/repo_format.py"]).strip(),
                       "ans_numstat": git(["diff", "--numstat", PARENT, HEAD, "--", "naroth/naroth_cli/repo_answers.py"]).strip()}))

    code = (
        "import json\n"
        "import naroth_cli.repo_answers as ra\n"
        "import naroth_cli.repo_format as rf\n"
        "print(json.dumps({'import_ok': True,"
        " 'asked': hasattr(rf, '_asked_symbol_name'),"
        " 'generic': hasattr(rf, '_asked_generic_noun'),"
        " 'pick': hasattr(rf, '_pick_asked_name'),"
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
           and pkg.get("generic") and pkg.get("pick") and pkg.get("is_there")
           and pkg.get("explicit") and pkg.get("subject") and pkg.get("symbol")
           and pkg.get("answer_symbol_same"),
           json.dumps(pkg))

    data["worktree_clean_after"] = {
        "new": git_wt(["status", "--porcelain"], NEW_WT) == "",
        "old": git_wt(["status", "--porcelain"], OLD_WT) == "",
        "base": git_wt(["status", "--porcelain"], BASE_WT) == "",
    }
    record("Worktrees still clean after all probes", all(data["worktree_clean_after"].values()),
           json.dumps(data["worktree_clean_after"]))
    passed = sum(1 for c in CHECKS if c["status"] == "PASS")
    failed = sum(1 for c in CHECKS if c["status"] == "FAIL")
    out = {"head": HEAD, "parent": PARENT, "baseline": BASELINE,
           "summary": {"total": len(CHECKS), "pass": passed, "fail": failed,
                       "limit": 0},
           "checks": CHECKS, "data": data}
    (HERE / "round111_hygiene.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("HYGIENE SUMMARY", passed, "PASS", failed, "FAIL", 0, "LIMIT")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
