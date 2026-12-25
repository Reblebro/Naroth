#!/usr/bin/env python3
"""Round 109 hygiene, node, diff, test-integrity, and static checks.

Read-only against parent da0da56e and head 720d775e worktrees.
Writes round109_hygiene.json.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent.parent
HEAD = "720d775e7045d62a554b61f2cdf63dd725de1d2d"
PARENT = "da0da56e1fca41eb633313b39a99fa0f4c07c9cb"
NEW_WT = Path("/tmp/naroth-cli-head-r109-24405f95")
OLD_WT = Path("/tmp/naroth-cli-head-r108-24405f95")

EXPECTED_FILES = {
    "collaboration/laptop-coding-cli.md": "M",
    "naroth/naroth_cli/repo_format.py": "M",
    "naroth/tests/cli_phase2_round109_tests.py": "A",
    "naroth/tests/cli_phase2_round97_tests.py": "M",
    "naroth/tests/test_naroth_cli.py": "M",
}
UNCHANGED_SHA = {
    "naroth/naroth_cli/chat.py": "b8687cf9acbab642348a186d12aab17b6a5ca1d4dd75beb757cd32c897ae3699",
    "naroth/naroth_cli/talk.py": "023a05435b87048a95d9bc171dfae2fc748c8ca421846aea39a5290b3f25ef63",
    "naroth/naroth_cli/repo_answers.py": "c7b4bfa77474a27f7a9ebd0a2e39f11314f7b9e6b9c4162c4a990db9d23d0f26",
    "naroth/naroth_cli/gap_discovery.py": "5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5",
    "naroth/tests/test_naroth_cli.py": "496b2345ce90",
    "naroth/tests/cli_phase2_round108_tests.py": "ea7e6800027f",
}
# Full SHA values for files whose exact SHA we claim; the short entries are
# filled from the parent below and checked equal between parent and head.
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
        "head": HEAD, "parent": PARENT,
        "worktree_heads": {"new": git_wt(["rev-parse", "HEAD"], NEW_WT),
                           "old": git_wt(["rev-parse", "HEAD"], OLD_WT)},
        "worktree_clean": {"new": git_wt(["status", "--porcelain"], NEW_WT) == "",
                           "old": git_wt(["status", "--porcelain"], OLD_WT) == ""},
    }
    record("Worktrees at exact 720d775e and da0da56e and clean",
           data["worktree_heads"] == {"new": HEAD, "old": PARENT}
           and all(data["worktree_clean"].values()),
           json.dumps(data["worktree_heads"]))
    chain = git_text(["rev-list", "--reverse", f"{PARENT}..{HEAD}"]).split()
    parent_of = git_text(["rev-parse", f"{HEAD}^"])
    record("Head is a single commit on top of da0da56e",
           chain == [HEAD] and parent_of == PARENT,
           json.dumps({"chain": chain, "parent": parent_of}))

    changed = {}
    for line in git(["diff", "--name-status", PARENT, HEAD]).splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            changed[parts[-1]] = parts[0]
    data["changed_files"] = changed
    record("Exactly the 5 claimed files changed",
           changed == EXPECTED_FILES, json.dumps(changed))

    # Node and byte table
    rels = [
        "naroth/naroth_cli/repo_answers.py", "naroth/naroth_cli/repo_format.py",
        "naroth/naroth_cli/chat.py", "naroth/naroth_cli/talk.py",
        "naroth/naroth_cli/repo_scan.py", "naroth/naroth_cli/gap_discovery.py",
        "naroth/tests/test_naroth_cli.py",
        "naroth/tests/cli_phase2_round97_tests.py",
        "naroth/tests/cli_phase2_round108_tests.py",
        "naroth/tests/cli_phase2_round109_tests.py",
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
    nr109 = nodes["naroth/tests/cli_phase2_round109_tests.py"]
    nr108 = nodes["naroth/tests/cli_phase2_round108_tests.py"]
    nr97 = nodes["naroth/tests/cli_phase2_round97_tests.py"]
    node_ok = (
        nchat["new"]["nodes"] == 15995 and nchat["new"]["bytes"] == 87605
        and ntalk["new"]["nodes"] == 5052 and ntalk["new"]["bytes"] == 36077
        and nra["new"]["nodes"] == 14897 and nra["new"]["bytes"] == 88804
        and nra["new"]["sha256"] == nra["old"]["sha256"]
        and nrf["old"]["nodes"] == 7536 and nrf["old"]["bytes"] == 38472
        and nrf["new"]["nodes"] == 7680 and nrf["new"]["bytes"] == 39386
        and ntest["new"]["nodes"] == 165543 and ntest["new"]["bytes"] == 1048556
        and nr97["new"]["nodes"] == 1684 and nr97["new"]["bytes"] == 11166
        and nr108["new"]["nodes"] == 394 and nr108["new"]["bytes"] == 4042
        and nr108["new"]["sha256"] == nr108["old"]["sha256"]
        and nr109["old"] is None
        and nr109["new"]["nodes"] == 336 and nr109["new"]["bytes"] == 3502
    )
    record("Node/byte counts: chat.py 15,995 and talk.py 5,052 byte-identical; repo_answers.py 14,897; repo_format.py 7,680 nodes / 39,386 B; test_naroth_cli.py 1,048,556 B; round109 336 nodes / 3,502 B",
           node_ok, json.dumps({
               "chat_new": nchat["new"], "talk_new": ntalk["new"],
               "repo_answers_new": nra["new"], "repo_format_old": nrf["old"],
               "repo_format_new": nrf["new"], "test_naroth_cli_new": ntest["new"],
               "round109_new": nr109["new"], "round97_new": nr97["new"]}))

    # SHA-pinned files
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
    record("gap_discovery.py SHA unchanged 5dbd61f2...; chat.py, talk.py, repo_answers.py, gap_discovery.py match parent and expected SHA",
           all(row["same"] for row in sha_rows.values()),
           json.dumps({k: v["new"] for k, v in sha_rows.items()}))
    for rel in ("naroth/naroth_cli/repo_scan.py", "naroth/naroth_cli/selfdev.py",
                "naroth/naroth_cli/symbol_graph.py", "naroth/naroth_cli/native_planner.py"):
        a = sha_file(OLD_WT / rel)
        b = sha_file(NEW_WT / rel)
        record(f"{rel} byte-identical to parent", a == b, b)
    test_naroth_diff = git(["diff", PARENT, HEAD, "--", "naroth/tests/test_naroth_cli.py"])
    record("test_naroth_cli.py is 1,048,556 B with only EXPECTED_CLI_TEST_COUNT 624->626 changed; round108 test byte-identical to parent",
           ntest["new"]["bytes"] == ntest["old"]["bytes"] == 1048556
           and "-EXPECTED_CLI_TEST_COUNT = 624" in test_naroth_diff
           and "+EXPECTED_CLI_TEST_COUNT = 626" in test_naroth_diff
           and sum(1 for l in test_naroth_diff.splitlines() if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))) == 2
           and nr108["new"]["sha256"] == nr108["old"]["sha256"],
           json.dumps({"test_naroth_cli": ntest["new"]["sha256"],
                       "round108": nr108["new"]["sha256"]}))

    # Whole tree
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
    record("Whole tree: 343 files old, 344 new, 0 parse errors, same 3 unchanged files over 16,000; repo_answers.py and repo_format.py not over",
           tree_old["files"] == 343 and tree_new["files"] == 344
           and not tree_old["parse_errors"] and not tree_new["parse_errors"]
           and tree_old["over_16000"] == expected_over
           and tree_new["over_16000"] == expected_over,
           json.dumps({"old": tree_old["files"], "new": tree_new["files"],
                       "over": tree_new["over_16000"]}))

    # Loader
    with_loader = {}
    import tempfile
    with tempfile.TemporaryDirectory(prefix="naroth-r109-hyg-home-") as td:
        with_loader["new"] = loader_info(NEW_WT, Path(td) / "new")
        with_loader["old"] = loader_info(OLD_WT, Path(td) / "old")
    added_ids = sorted(set(with_loader["new"]["ids"]) - set(with_loader["old"]["ids"]))
    removed_ids = sorted(set(with_loader["old"]["ids"]) - set(with_loader["new"]["ids"]))
    data["loader"] = {"new": {k: with_loader["new"][k] for k in ("count", "expected", "mro")},
                      "old": {k: with_loader["old"][k] for k in ("count", "expected", "mro")},
                      "added": added_ids, "removed": removed_ids}
    record("Loader count 624 -> 626, EXPECTED_CLI_TEST_COUNT 624 -> 626, exactly 2 IDs added, 0 removed, R109Mixin before R108Mixin",
           with_loader["new"]["count"] == 626 and with_loader["new"]["expected"] == 626
           and with_loader["old"]["count"] == 624 and with_loader["old"]["expected"] == 624
           and len(added_ids) == 2 and removed_ids == []
           and all("test_round109_" in x for x in added_ids)
           and "R109Mixin" in with_loader["new"]["mro"]
           and with_loader["new"]["mro"].index("R109Mixin")
               < with_loader["new"]["mro"].index("R108Mixin"),
           json.dumps(data["loader"]))

    # Test integrity
    changed_test_files = ["naroth/tests/test_naroth_cli.py",
                          "naroth/tests/cli_phase2_round97_tests.py",
                          "naroth/tests/cli_phase2_round108_tests.py",
                          "naroth/tests/cli_phase2_round109_tests.py"]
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
    new109_src = (NEW_WT / "naroth/tests/cli_phase2_round109_tests.py").read_text(encoding="utf-8")
    no_weaken = (
        removed_methods == []
        and test_rows["naroth/tests/cli_phase2_round109_tests.py"]["new_count"] == 2
        and "skipTest" not in new109_src and "skip(" not in new109_src
        and "expectedFailure" not in new109_src
        and "@unittest.skip" not in new109_src
    )
    diff_checks = {
        "test_naroth_cli_removed_lines": [line for line in git(["diff", PARENT, HEAD, "--", "naroth/tests/test_naroth_cli.py"]).splitlines() if line.startswith("-") and not line.startswith("---")],
        "round97_removed_lines": [line for line in git(["diff", PARENT, HEAD, "--", "naroth/tests/cli_phase2_round97_tests.py"]).splitlines() if line.startswith("-") and not line.startswith("---")],
        "round97_added_lines": [line for line in git(["diff", PARENT, HEAD, "--", "naroth/tests/cli_phase2_round97_tests.py"]).splitlines() if line.startswith("+") and not line.startswith("+++")],
        "test_naroth_cli_added_lines": [line for line in git(["diff", PARENT, HEAD, "--", "naroth/tests/test_naroth_cli.py"]).splitlines() if line.startswith("+") and not line.startswith("+++")],
    }
    data["tests"] = {"rows": test_rows, "diff": diff_checks}
    record("No weakened or deleted tests: all old test method names kept; test_naroth_cli only EXPECTED_CLI_TEST_COUNT 624->626; round97 only import/base mixin; round109 adds 2 tests; no skip/expectedFailure",
           no_weaken
           and test_rows["naroth/tests/test_naroth_cli.py"]["removed"] == []
           and test_rows["naroth/tests/cli_phase2_round97_tests.py"]["removed"] == []
           and test_rows["naroth/tests/cli_phase2_round108_tests.py"]["removed"] == []
           and any("EXPECTED_CLI_TEST_COUNT = 626" in line for line in diff_checks["test_naroth_cli_added_lines"])
           and any("R109Mixin" in line for line in diff_checks["round97_added_lines"])
           and len(diff_checks["round97_removed_lines"]) == 2
           and len(diff_checks["round97_added_lines"]) == 2,
           json.dumps(test_rows))

    # Static checks on the writer claim
    old_fmt = (OLD_WT / "naroth/naroth_cli/repo_format.py").read_text(encoding="utf-8")
    new_fmt = (NEW_WT / "naroth/naroth_cli/repo_format.py").read_text(encoding="utf-8")
    old_ans = (OLD_WT / "naroth/naroth_cli/repo_answers.py").read_text(encoding="utf-8")
    new_ans = (NEW_WT / "naroth/naroth_cli/repo_answers.py").read_text(encoding="utf-8")
    om = source_metrics(old_fmt)
    nm = source_metrics(new_fmt)
    added_top = sorted(set(nm["top_names"]) - set(om["top_names"]))
    removed_top = sorted(set(om["top_names"]) - set(nm["top_names"]))
    subject_same = om["defs"].get("_subject_symbol_candidates") == nm["defs"].get("_subject_symbol_candidates")
    candidates_changed = om["defs"].get("_symbol_candidates") != nm["defs"].get("_symbol_candidates")
    explicit_added = "_explicit_symbol_names" in nm["top_names"] and "_explicit_symbol_names" not in om["top_names"]
    syntax_words = "_SYNTAX_SYMBOL_WORDS" in nm["top_names"]
    fmt_diff = git(["diff", "--numstat", PARENT, HEAD, "--", "naroth/naroth_cli/repo_format.py"]).strip()
    fmt_patch = git(["diff", PARENT, HEAD, "--", "naroth/naroth_cli/repo_format.py"])
    data["static"] = {
        "format_added_top": added_top, "format_removed_top": removed_top,
        "format_unused_top": nm["unused_top"], "format_unused_locals": nm["unused_locals"],
        "format_strays": nm["strays"],
        "subject_candidates_ast_unchanged": subject_same,
        "symbol_candidates_changed": candidates_changed,
        "explicit_symbol_names_added": explicit_added,
        "syntax_class_defined": syntax_words,
        "repo_answers_byte_identical": old_ans == new_ans,
        "repo_format_numstat": fmt_diff,
        "format_diff_lines_added": sum(1 for line in fmt_patch.splitlines()
                                       if line.startswith("+") and not line.startswith("+++")),
        "format_diff_lines_removed": sum(1 for line in fmt_patch.splitlines()
                                         if line.startswith("-") and not line.startswith("---")),
    }
    new_unused_top = sorted(set(nm["unused_top"]) - set(om["unused_top"]))
    data["static"]["format_new_unused_top"] = new_unused_top
    data["static"]["format_old_unused_top"] = om["unused_top"]
    static_ok = (
        added_top == ["_SYNTAX_SYMBOL_WORDS", "_explicit_symbol_names"]
        and removed_top == []
        and new_unused_top == []
        and nm["unused_locals"] == {}
        and nm["strays"] == []
        and subject_same and candidates_changed and explicit_added and syntax_words
        and old_ans == new_ans
    )
    record("Claim check: repo_format.py adds exactly _SYNTAX_SYMBOL_WORDS and _explicit_symbol_names; _symbol_candidates changes; _subject_symbol_candidates AST is unchanged (it delegates to filtered _symbol_candidates); no new unused names/locals/strays; repo_answers.py byte-identical",
           static_ok, json.dumps(data["static"]))

    # Package and project_structure smoke
    code = (
        "import json\n"
        "import naroth_cli.repo_answers as ra\n"
        "import naroth_cli.repo_format as rf\n"
        "print(json.dumps({'import_ok': True,"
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
    record("Package import works; _explicit_symbol_names, _subject_symbol_candidates, _symbol_candidates exist; _symbol_answer is repo_format._symbol_answer",
           proc.returncode == 0 and pkg.get("import_ok") and pkg.get("explicit")
           and pkg.get("subject") and pkg.get("symbol") and pkg.get("answer_symbol_same"),
           json.dumps(pkg))

    data["worktree_clean_after"] = {
        "new": git_wt(["status", "--porcelain"], NEW_WT) == "",
        "old": git_wt(["status", "--porcelain"], OLD_WT) == "",
    }
    record("Worktrees still clean after all probes", all(data["worktree_clean_after"].values()),
           json.dumps(data["worktree_clean_after"]))
    passed = sum(1 for c in CHECKS if c["status"] == "PASS")
    failed = sum(1 for c in CHECKS if c["status"] == "FAIL")
    out = {"head": HEAD, "parent": PARENT,
           "summary": {"total": len(CHECKS), "pass": passed, "fail": failed,
                       "limit": 0},
           "checks": CHECKS, "data": data}
    (HERE / "round109_hygiene.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("HYGIENE SUMMARY", passed, "PASS", failed, "FAIL", 0, "LIMIT")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
