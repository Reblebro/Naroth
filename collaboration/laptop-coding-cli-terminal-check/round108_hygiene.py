#!/usr/bin/env python3
"""Static hygiene, node, regression and package checks for Round 108.

Read-only against the exact head worktree da0da56e and old worktree 8fbbac3.
Writes round108_hygiene.json.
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
HEAD = "da0da56e1fca41eb633313b39a99fa0f4c07c9cb"
PARENT = "8fbbac3ac1d5a25d8124875ed5fcf6f7e058dd93"
NEW_WT = Path("/tmp/naroth-cli-head-r108-24405f95")
OLD_WT = Path("/tmp/naroth-cli-old-r108-24405f95")
EXPECTED_FILES = {
    "collaboration/laptop-coding-cli.md": "M",
    "naroth/naroth_cli/repo_answers.py": "M",
    "naroth/naroth_cli/repo_format.py": "M",
    "naroth/tests/cli_phase2_round108_tests.py": "A",
    "naroth/tests/cli_phase2_round97_tests.py": "M",
    "naroth/tests/test_naroth_cli.py": "M",
}
TEST_METHODS = [
    "test_round108_stopword_symbol_names_answer_in_api_and_cli",
    "test_round108_subject_wins_over_perf_modifier_in_api_and_cli",
    "test_round108_perf_word_lookup_without_definition_never_summarizes",
]
EXPECTED_SHA = {
    "naroth/naroth_cli/talk.py": "023a05435b87048a95d9bc171dfae2fc748c8ca421846aea39a5290b3f25ef63",
    "naroth/naroth_cli/chat.py": "b8687cf9acbab642348a186d12aab17b6a5ca1d4dd75beb757cd32c897ae3699",
    "naroth/naroth_cli/native_planner.py": "2292c6d0093a2df5c6c62d74ff4075cfc78b389dc227211a6f3590a8146ca510",
    "naroth/naroth_cli/gap_discovery.py": "5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5",
    "naroth/naroth_cli/selfdev.py": "d40478dc72856d7532269b81c5f2fddfeeb5d455d5ffc560b92013305d2cc72c",
    "naroth/naroth_cli/symbol_graph.py": "3ec83877a4b543a2cd4727bf905c115e7806a52b42ec987415b7ebd5e0d36410",
    "naroth/naroth_cli/repo_scan.py": "5fa449a2c1c804a2b294c1d911e21d4c840246be9c2c3f33a1fecfbafd33acea",
}
CHECKS: list[dict] = []

NS_CODE = r'''
import json
import naroth_cli.repo_answers as m
from naroth_cli import repo_format
names = sorted(n for n in vars(m) if not (n.startswith("__") and n.endswith("__")))
moved = ["_RUNTIME_LIMIT_RE", "_RUNTIME_WORD_RE", "_RUNTIME_MEASURE_RE",
         "_RUNTIME_DEFINED_RE", "_RUNTIME_CONTEXT_RE", "_runtime_refuses",
         "_mask_paths", "_symbol_candidates", "_RELATION_BOUNDARY_RE"]
print(json.dumps({
    "names": names,
    "public": [n for n in names if not n.startswith("_")],
    "moved_from_format": [n for n in moved
                          if getattr(m, n, object()) is getattr(repo_format, n, object())],
    "forbidden_absent": [n for n in ("_RUNTIME_LOOKUP_RE", "_RUNTIME_STOP_ID")
                         if n not in vars(m)],
    "symbol_answer_from_format": (getattr(m, "_symbol_answer", None)
                                  is getattr(repo_format, "_symbol_answer", None)),
    "repo_format_has_capture_stop": "_SYMBOL_CAPTURE_STOP" in vars(repo_format),
    "subject_candidates_in_format": hasattr(repo_format, "_subject_symbol_candidates"),
    "file": m.__file__,
}))
'''

EXERCISE_CODE = r'''
import json, pathlib, subprocess, tempfile
import naroth_cli.repo_answers as ra
FILES = {
    ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "-q"],
                                "docker_image": "naroth-test-image-not-present:0"}) + "\n",
    "pricing.py": (
        '"""Price calculations for the shop."""\n\n\n'
        "def apply_discount(amount, percent):\n"
        "    return amount - (amount * percent / 100)\n\n\n"
        "def line_total(price, qty):\n"
        "    return apply_discount(price * qty, 0)\n\n\n"
        "def tax_for(amount):\n"
        "    return round(amount * 0.2, 2)\n\n\n"
        "def legacy_price(amount):\n"
        "    return amount * 1.1\n"
    ),
    "storage.py": (
        '"""Load and store shop items."""\n\nimport json\n\n\n'
        "def load_items(path):\n"
        '    with open(path, "r", encoding="utf-8") as handle:\n'
        "        return json.load(handle)\n\n\n"
        "def save_items(path, items):\n"
        '    with open(path, "w", encoding="utf-8") as handle:\n'
        "        json.dump(items, handle)\n\n\n"
        "def legacy_export(items):\n"
        '    return "|".join(item["name"] for item in items)\n'
    ),
    "report.py": (
        '"""Build shop reports."""\n\nimport pricing\nimport storage\n\n\n'
        "def build_report(items):\n"
        "    total = 0\n"
        "    for item in items:\n"
        '        total += pricing.line_total(item["price"], item["qty"])\n'
        "    tax = pricing.tax_for(total)\n"
        '    return {"total": total, "tax": tax}\n\n\n'
        "def summarize(items):\n"
        "    return storage.load_items(items)\n"
    ),
    "cli.py": (
        '"""Command line entry point."""\n\nimport report\n\n\n'
        "def main(items):\n"
        "    return report.build_report(items)\n"
    ),
    "utils.py": (
        '"""Small text helpers."""\n\n\n'
        "def slugify(name):\n"
        '    return name.strip().lower().replace(" ", "-")\n\n\n'
        "def unused_helper(value):\n"
        "    return value * 2\n"
    ),
    "diagnostics.py": (
        '"""Diagnostics helpers."""\n\n\n'
        "def profile(x):\n"
        "    return x\n"
    ),
    "test_pricing.py": (
        "import unittest\n"
        "from pricing import apply_discount, line_total\n\n\n"
        "class PricingTests(unittest.TestCase):\n"
        "    def test_apply_discount(self):\n"
        "        self.assertEqual(apply_discount(100, 10), 90)\n\n"
        "    def test_line_total(self):\n"
        "        self.assertEqual(line_total(10, 3), 30)\n"
    ),
}
PROMPTS = [
    "Which files call storage.py?",
    "Is unused_helper dead code?",
    "Which functions in pricing.py have no tests?",
    "Which function in pricing.py is the slowest at runtime?",
    "Which file defines profile?",
    "Is there a profile function?",
    "What does profile mean?",
]
with tempfile.TemporaryDirectory() as td:
    repo = pathlib.Path(td)
    for rel, text in FILES.items():
        (repo / rel).write_text(text, encoding="utf-8")
    for args in (["init", "-q"], ["add", "."],
                 ["-c", "user.name=T", "-c", "user.email=t@example.invalid",
                  "commit", "-qm", "init"]):
        subprocess.run(["git", "-C", str(repo), *args], check=True,
                       capture_output=True, text=True)
    answers = {p: ra.answer_question(repo, p, "Simple") for p in PROMPTS}
    facts = {
        "file_callers": "report.py" in answers[PROMPTS[0]]
                        and "summarize" in answers[PROMPTS[0]],
        "dead_code": "unused_helper" in answers[PROMPTS[1]]
                     and "utils.py" in answers[PROMPTS[1]]
                     and ("zero callers" in answers[PROMPTS[1]]
                          or "never called" in answers[PROMPTS[1]]),
        "test_coverage": "tax_for" in answers[PROMPTS[2]]
                         and "legacy_price" in answers[PROMPTS[2]],
        "runtime": "cannot tell" in answers[PROMPTS[3]].lower()
                   and "profiling" in answers[PROMPTS[3]].lower(),
        "symbol_lookup": "profile" in answers[PROMPTS[4]].lower()
                         and "diagnostics.py" in answers[PROMPTS[4]].lower()
                         and "cannot tell" not in answers[PROMPTS[4]].lower(),
        "is_there_lookup": "profile is defined in diagnostics.py at line 4" in answers[PROMPTS[5]].lower()
                           and "def profile(x)" in answers[PROMPTS[5]].lower(),
        "what_does_mean": "profile is defined in diagnostics.py at line 4" in answers[PROMPTS[6]].lower()
                          and "cannot tell" not in answers[PROMPTS[6]].lower(),
    }
print(json.dumps({"import_ok": True, "answers": answers, "facts": facts}))
'''

PS_CODE = r'''
import json, pathlib
import project_structure
out = {}
for rel in ["naroth_cli/repo_answers.py", "naroth_cli/repo_scan.py",
            "naroth_cli/repo_format.py", "naroth_cli/chat.py",
            "tests/cli_phase2_round103_tests.py",
            "tests/cli_phase2_round104_tests.py",
            "tests/cli_phase2_round105_tests.py",
            "tests/cli_phase2_round106_tests.py",
            "tests/cli_phase2_round107_tests.py",
            "tests/cli_phase2_round108_tests.py",
            "naroth_cli/native_planner.py"]:
    data = pathlib.Path(rel).read_bytes()
    row = project_structure.inventory(data, rel.rsplit("/", 1)[-1])
    out[rel] = {"status": row.get("status"), "message": row.get("message"),
                "bytes": len(data)}
print(json.dumps(out))
'''


def record(name: str, ok: bool, detail: str = "", *, status: str | None = None) -> None:
    if status is None:
        status = "PASS" if ok else "FAIL"
    CHECKS.append({"name": name, "status": status, "detail": str(detail)[:6000]})
    print(f"{status} {name}: {str(detail)[:300]}", flush=True)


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


def git_wt(args: list[str], target: Path) -> str:
    proc = subprocess.run(
        ["git", "-c", "safe.directory=*", "-C", str(target), *args],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip())
    return proc.stdout.strip()


def sha256_commit(commit: str, path: str) -> str:
    return hashlib.sha256(git(["show", f"{commit}:{path}"], binary=True)).hexdigest()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def nodes_file(path: Path) -> int:
    return sum(1 for _ in ast.walk(ast.parse(path.read_text(encoding="utf-8"))))


def source_metrics(source: str) -> dict:
    tree = ast.parse(source)
    top_names = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            top_names.append(node.name)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    top_names.append(target.id)
    loads = {n.id for n in ast.walk(tree)
             if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    unused_top = [n for n in top_names if n not in loads]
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
                strays.append({"line": stmt.lineno,
                               "value": stmt.value.value})
    return {
        "nodes": sum(1 for _ in ast.walk(tree)),
        "top_names": sorted(top_names),
        "unused_top": sorted(unused_top),
        "unused_locals": unused_locals,
        "strays": strays,
    }


def main() -> int:
    payload: dict = {
        "head": HEAD,
        "parent": PARENT,
        "worktree_heads": {
            "new": git_wt(["rev-parse", "HEAD"], NEW_WT),
            "old": git_wt(["rev-parse", "HEAD"], OLD_WT),
        },
        "worktree_clean": {
            "new": git_wt(["status", "--porcelain"], NEW_WT) == "",
            "old": git_wt(["status", "--porcelain"], OLD_WT) == "",
        },
    }
    record("Worktrees at exact heads da0da56e and 8fbbac3 and clean",
           payload["worktree_heads"] == {"new": HEAD, "old": PARENT}
           and all(payload["worktree_clean"].values()),
           json.dumps({"heads": payload["worktree_heads"],
                       "clean": payload["worktree_clean"]}))

    chain = git_text(["rev-list", "--reverse", f"{PARENT}..{HEAD}"]).split()
    parent_of_head = git_text(["rev-parse", f"{HEAD}^"])
    record("Head is a single commit on top of 8fbbac3ac",
           chain == [HEAD] and parent_of_head == PARENT,
           json.dumps({"chain": chain, "parent": parent_of_head}))

    changed = {}
    for line in git(["diff", "--name-status", PARENT, HEAD]).splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            changed[parts[-1]] = parts[0]
    payload["changed_files"] = changed
    record("Only the 6 claimed files changed from 8fbbac3ac to da0da56e",
           changed == EXPECTED_FILES, json.dumps(changed))

    node_rels = [
        "naroth/naroth_cli/repo_answers.py",
        "naroth/naroth_cli/repo_scan.py",
        "naroth/naroth_cli/repo_format.py",
        "naroth/naroth_cli/chat.py",
        "naroth/naroth_cli/talk.py",
        "naroth/naroth_cli/native_planner.py",
        "naroth/naroth_cli/symbol_graph.py",
        "naroth/naroth_cli/gap_discovery.py",
        "naroth/naroth_cli/selfdev.py",
        "naroth/naroth_cli/session_resume.py",
        "naroth/tests/cli_phase2_round103_tests.py",
        "naroth/tests/cli_phase2_round104_tests.py",
        "naroth/tests/cli_phase2_round105_tests.py",
        "naroth/tests/cli_phase2_round106_tests.py",
        "naroth/tests/cli_phase2_round107_tests.py",
        "naroth/tests/cli_phase2_round108_tests.py",
        "naroth/tests/cli_phase2_round102_tests.py",
        "naroth/tests/cli_phase2_round97_tests.py",
        "naroth/tests/test_naroth_cli.py",
    ]
    nodes: dict[str, dict] = {}
    for rel in node_rels:
        row = {"limit": 16000}
        for label, tree in (("old", OLD_WT), ("new", NEW_WT)):
            path = tree / rel
            if not path.exists():
                row[label] = None
                continue
            row[label] = {
                "nodes": nodes_file(path),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        nodes[rel] = row
    payload["nodes"] = nodes
    nr = nodes["naroth/naroth_cli/repo_answers.py"]
    nf = nodes["naroth/naroth_cli/repo_format.py"]
    nchat = nodes["naroth/naroth_cli/chat.py"]
    ntalk = nodes["naroth/naroth_cli/talk.py"]
    nr103 = nodes["naroth/tests/cli_phase2_round103_tests.py"]
    nr104 = nodes["naroth/tests/cli_phase2_round104_tests.py"]
    nr105 = nodes["naroth/tests/cli_phase2_round105_tests.py"]
    nr106 = nodes["naroth/tests/cli_phase2_round106_tests.py"]
    nr107 = nodes["naroth/tests/cli_phase2_round107_tests.py"]
    nr108 = nodes["naroth/tests/cli_phase2_round108_tests.py"]
    nr97 = nodes["naroth/tests/cli_phase2_round97_tests.py"]
    nt = nodes["naroth/tests/test_naroth_cli.py"]
    claims_ok = (
        nr["old"]["nodes"] == 15220 and nr["old"]["bytes"] == 90768
        and nr["new"]["nodes"] == 14897 and nr["new"]["bytes"] == 88804
        and nr["new"]["nodes"] - nr["old"]["nodes"] == -323
        and nf["old"]["nodes"] == 6543 and nf["old"]["bytes"] == 32185
        and nf["new"]["nodes"] == 7536 and nf["new"]["bytes"] == 38472
        and nchat["old"]["nodes"] == 15995 and nchat["new"]["nodes"] == 15995
        and nchat["old"]["bytes"] == 87605 and nchat["new"]["bytes"] == 87605
        and ntalk["new"]["nodes"] == 5052 and ntalk["new"]["bytes"] == 36077
        and nodes["naroth/naroth_cli/repo_scan.py"]["new"]["nodes"] == 5886
        and nr103["old"]["nodes"] == 389 and nr103["new"]["nodes"] == 389
        and nr103["old"]["bytes"] == 5602 and nr103["new"]["bytes"] == 5602
        and nr104["old"]["nodes"] == 547 and nr104["new"]["nodes"] == 547
        and nr104["old"]["bytes"] == 4845 and nr104["new"]["bytes"] == 4845
        and nr105["old"]["nodes"] == 495 and nr105["new"]["nodes"] == 495
        and nr105["old"]["bytes"] == 4554 and nr105["new"]["bytes"] == 4554
        and nr106["old"]["nodes"] == 625 and nr106["new"]["nodes"] == 625
        and nr106["old"]["bytes"] == 5007 and nr106["new"]["bytes"] == 5007
        and nr107["old"]["nodes"] == 1038 and nr107["new"]["nodes"] == 1038
        and nr107["old"]["bytes"] == 7670 and nr107["new"]["bytes"] == 7670
        and nr108["old"] is None and nr108["new"]["nodes"] == 394
        and nr108["new"]["bytes"] == 4042
        and nr97["old"]["nodes"] == 1684 and nr97["new"]["nodes"] == 1684
        and nr97["old"]["bytes"] == 11166 and nr97["new"]["bytes"] == 11166
        and nt["old"]["nodes"] == 165543 and nt["new"]["nodes"] == 165543
        and nt["old"]["bytes"] == 1048556 and nt["new"]["bytes"] == 1048556
    )
    payload["node_claims"] = {
        "repo_answers_old": nr["old"], "repo_answers_new": nr["new"],
        "repo_format_old": nf["old"], "repo_format_new": nf["new"],
        "chat_old": nchat["old"], "chat_new": nchat["new"],
        "talk_new": ntalk["new"],
        "round103_test": nr103["new"], "round104_test": nr104["new"],
        "round105_test_new": nr105["new"],
        "round106_test_new": nr106["new"], "round107_test_new": nr107["new"],
        "round108_test_new": nr108["new"],
        "round97_test": nr97["new"], "test_naroth_cli": nt["new"],
    }
    record("Node and byte counts match writer claims: repo_answers 15,220->14,897 (delta -323; 90,768->88,804 B), repo_format 6,543->7,536 nodes (32,185->38,472 B), chat 15,995 and talk 5,052 unchanged bytes, round108 394 nodes / 4,042 B, round107 1,038/7,670 unchanged, test_naroth_cli 1,048,556 B",
           claims_ok, json.dumps(payload["node_claims"]))
    record("repo_answers.py 14,897 and chat.py 15,995 are under the 16,000 node limit (1,103 and 5 margin); repo_format 7,536 and new round108 test 394",
           nr["new"]["nodes"] <= 16000 and nchat["new"]["nodes"] <= 16000
           and nf["new"]["nodes"] <= 16000 and nr108["new"]["nodes"] <= 16000
           and 16000 - nr["new"]["nodes"] == 1103,
           json.dumps({"repo_answers_margin": 16000 - nr["new"]["nodes"],
                       "repo_format_margin": 16000 - nf["new"]["nodes"],
                       "chat_margin": 16000 - nchat["new"]["nodes"],
                       "round108_nodes": nr108["new"]["nodes"]}))

    unchanged_sha = {}
    for rel, expected in EXPECTED_SHA.items():
        old_sha = sha256_commit(PARENT, rel)
        new_sha = sha256_commit(HEAD, rel)
        unchanged_sha[rel] = {
            "old": old_sha, "new": new_sha,
            "blob_old": git_text(["rev-parse", f"{PARENT}:{rel}"]),
            "blob_new": git_text(["rev-parse", f"{HEAD}:{rel}"]),
            "same": old_sha == new_sha == expected,
        }
    payload["unchanged_sha256"] = unchanged_sha
    record("talk.py, chat.py and native_planner.py are byte-identical to 8fbbac3ac; symbol_graph, gap_discovery, selfdev and repo_scan too",
           all(row["same"] for row in unchanged_sha.values()),
           json.dumps({k: v["new"] for k, v in unchanged_sha.items()}))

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
        over.sort(key=lambda item: (-item["nodes"], item["file"]))
        return {"files": count, "parse_errors": errors, "over_16000": over}

    tree_old = scan_tree(OLD_WT)
    tree_new = scan_tree(NEW_WT)
    payload["whole_tree"] = {"old": tree_old, "new": tree_new}
    expected_over = [
        {"file": "naroth/tests/test_naroth_cli.py", "nodes": 165543,
         "bytes": 1048556},
        {"file": "naroth/naroth_cli/native_planner.py", "nodes": 58067,
         "bytes": 303442},
        {"file": "naroth/naroth_cli/selfdev.py", "nodes": 16749,
         "bytes": 99926},
    ]
    record("Whole-tree scan: 342 files old, 343 files new (one new test), 0 parse errors, same 3 unchanged files over 16,000; repo_answers.py and repo_format.py are not over",
           tree_new["files"] == 343 and tree_old["files"] == 342
           and not tree_new["parse_errors"] and tree_new["over_16000"] == expected_over
           and tree_old["over_16000"] == expected_over,
           json.dumps(tree_new["over_16000"]))

    old_answer_src = (OLD_WT / "naroth/naroth_cli/repo_answers.py").read_text(encoding="utf-8")
    new_answer_src = (NEW_WT / "naroth/naroth_cli/repo_answers.py").read_text(encoding="utf-8")
    old_format_src = (OLD_WT / "naroth/naroth_cli/repo_format.py").read_text(encoding="utf-8")
    new_format_src = (NEW_WT / "naroth/naroth_cli/repo_format.py").read_text(encoding="utf-8")
    old_metrics = source_metrics(old_answer_src)
    new_metrics = source_metrics(new_answer_src)
    old_fmt_metrics = source_metrics(old_format_src)
    new_fmt_metrics = source_metrics(new_format_src)
    added_top = sorted(set(new_metrics["top_names"]) - set(old_metrics["top_names"]))
    removed_top = sorted(set(old_metrics["top_names"]) - set(new_metrics["top_names"]))
    new_unused_top = set(new_metrics["unused_top"]) - set(old_metrics["unused_top"])
    fmt_added = sorted(set(new_fmt_metrics["top_names"]) - set(old_fmt_metrics["top_names"]))
    fmt_removed = sorted(set(old_fmt_metrics["top_names"]) - set(new_fmt_metrics["top_names"]))
    fmt_added_unimported = [name for name in fmt_added
                            if not re.search(r"\b" + re.escape(name) + r"\b", new_answer_src)
                            and len(re.findall(r"\b" + re.escape(name) + r"\b", new_format_src)) < 2]
    moved_expected = sorted([
        "_RUNTIME_LIMIT_RE", "_RUNTIME_WORD_RE", "_RUNTIME_MEASURE_RE",
        "_mask_paths", "_runtime_refuses",
    ])
    fmt_expected = sorted(moved_expected + [
        "_RELATION_BOUNDARY_RE", "_RUNTIME_DEFINED_RE", "_RUNTIME_CONTEXT_RE",
        "_RUNTIME_MODIFIER_RE", "_symbol_candidates", "_subject_symbol_candidates",
    ])
    dead_removed = all(name not in new_metrics["top_names"]
                       for name in ("_RUNTIME_LOOKUP_RE", "_RUNTIME_STOP_ID"))
    capture_stop_reads = len(re.findall(r"\b_SYMBOL_CAPTURE_STOP\b", new_format_src))
    static_ok = (
        added_top == []
        and set(removed_top) == set(moved_expected)
        and not new_unused_top
        and not new_metrics["unused_locals"]
        and new_metrics["unused_top"] == ["_ARGUMENT_ACTION_RE", "_CODE_CALL_RE", "is_repo_question"]
        and fmt_removed == []
        and fmt_added == fmt_expected
        and not fmt_added_unimported
        and not new_fmt_metrics["unused_locals"]
        and dead_removed
        and capture_stop_reads == 2
    )
    payload["static"] = {
        "added_top_names": added_top,
        "removed_top_names": removed_top,
        "unused_top_old": old_metrics["unused_top"],
        "unused_top_new": new_metrics["unused_top"],
        "new_unused_top": sorted(new_unused_top),
        "unused_locals_new": new_metrics["unused_locals"],
        "unused_locals_old": old_metrics["unused_locals"],
        "format_added_top": fmt_added,
        "format_removed_top": fmt_removed,
        "format_added_not_in_repo_answers": fmt_added_unimported,
        "format_unused_locals": new_fmt_metrics["unused_locals"],
        "runtime_lookup_and_stop_deleted": dead_removed,
        "symbol_capture_stop_reads": capture_stop_reads,
    }
    record("Static: repo_answers.py adds no top-level names; the 5 runtime/symbol helpers (_RUNTIME_LIMIT_RE, _RUNTIME_WORD_RE, _RUNTIME_MEASURE_RE, _mask_paths, _runtime_refuses) moved to repo_format.py; repo_answers imports 9 names from repo_format; _RUNTIME_LOOKUP_RE and _RUNTIME_STOP_ID stay deleted; _SYMBOL_CAPTURE_STOP appears 2 times in repo_format (definition plus 1 use); no new unused names or locals",
           static_ok, json.dumps(payload["static"]))

    old_strays = old_metrics["strays"]
    new_strays = new_metrics["strays"]
    new_fmt_strays = new_fmt_metrics["strays"]
    old_fmt_strays = old_fmt_metrics["strays"]
    stray_ok = (
        len(old_strays) == len(new_strays) == 1
        and old_strays[0]["value"] == new_strays[0]["value"]
        and old_fmt_strays == [] and new_fmt_strays == []
    )
    payload["strays"] = {"old": old_strays, "new": new_strays,
                        "format_old": old_fmt_strays, "format_new": new_fmt_strays}
    record("No stray string literal added by Round 108; the one pre-existing duplicate docstring in repo_answers.py is unchanged and repo_format.py has none",
           stray_ok, json.dumps({"old_lines": [s["line"] for s in old_strays],
                                 "new_lines": [s["line"] for s in new_strays],
                                 "same_value": old_strays and new_strays
                                 and old_strays[0]["value"] == new_strays[0]["value"],
                                 "format_strays": new_fmt_strays}))
    record("No added debug print, breakpoint, pdb, TODO or FIXME lines in the diff",
           not [line for line in git(["diff", PARENT, HEAD, "--",
                                      "naroth/naroth_cli/repo_answers.py",
                                      "naroth/naroth_cli/repo_format.py",
                                      "naroth/tests/cli_phase2_round108_tests.py"]).splitlines()
                if line.startswith("+") and not line.startswith("+++")
                and re.search(r"\b(?:print\(|breakpoint|pdb|TODO|FIXME)\b", line)],
           "checked added lines")

    test_path = NEW_WT / "naroth/tests/cli_phase2_round108_tests.py"
    test_text = test_path.read_text(encoding="utf-8")
    test_metrics = source_metrics(test_text)
    methods = re.findall(r"^\s+def (test_[A-Za-z0-9_]+)\(", test_text, re.M)
    skip_hits = re.findall(
        r"\b(?:skipTest|skipIf|skipUnless|expectedFailure|unittest\.skip)\b",
        test_text)
    imports_lines = [line.strip() for line in test_text.splitlines()
                     if line.startswith("import ") or line.startswith("from ")
                     or line.strip().startswith("import ")]
    allowed_prefixes = ("from __future__", "from naroth_cli import",
                        "from tests.cli_phase2_round107_tests import")
    test_ok = (
        methods == TEST_METHODS and not skip_hits
        and all(line.startswith(allowed_prefixes) for line in imports_lines)
        and not test_metrics["unused_locals"]
        and len(test_metrics["strays"]) == 0
    )
    payload["round108_test"] = {
        "methods": methods, "skip_hits": skip_hits,
        "imports": imports_lines,
        "unused_locals": test_metrics["unused_locals"],
        "strays": test_metrics["strays"],
    }
    record("Round 108 test file has exactly the 3 claimed tests, no skips, only stdlib/local imports, no unused locals or stray literals",
           test_ok, json.dumps(payload["round108_test"]))

    r97 = (NEW_WT / "naroth/tests/cli_phase2_round97_tests.py").read_text(encoding="utf-8")
    r97_diff = [line for line in git(["diff", "--unified=0", PARENT, HEAD,
                                      "--", "naroth/tests/cli_phase2_round97_tests.py"]).splitlines()
                if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))]
    main_diff = [line for line in git(["diff", "--unified=0", PARENT, HEAD,
                                       "--", "naroth/tests/test_naroth_cli.py"]).splitlines()
                 if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))]
    chain_info = {
        "r108_class": re.findall(r"^class R108Mixin\(([^)]*)\):", test_text, re.M),
        "r97_import": re.findall(
            r"^from tests\.cli_phase2_round108_tests import (\S+)", r97, re.M),
        "r97_class": re.findall(r"^class R97Mixin\(([^)]*)\):", r97, re.M),
        "expected_count_literal": re.findall(
            r"^EXPECTED_CLI_TEST_COUNT = (\d+)$",
            (NEW_WT / "naroth/tests/test_naroth_cli.py").read_text(encoding="utf-8"),
            re.M),
    }
    expected_r97 = [
        "-from tests.cli_phase2_round107_tests import R107Mixin",
        "+from tests.cli_phase2_round108_tests import R108Mixin",
        "-class R97Mixin(R107Mixin):",
        "+class R97Mixin(R108Mixin):",
    ]
    expected_main = [
        "-EXPECTED_CLI_TEST_COUNT = 621",
        "+EXPECTED_CLI_TEST_COUNT = 624",
    ]
    mixin_ok = (
        chain_info["r108_class"] == ["R107Mixin"]
        and chain_info["r97_import"] == ["R108Mixin"]
        and chain_info["r97_class"] == ["R108Mixin"]
        and chain_info["expected_count_literal"] == ["624"]
        and r97_diff == expected_r97 and main_diff == expected_main
    )
    payload["chain"] = {"info": chain_info, "r97_diff": r97_diff,
                        "main_diff": main_diff}
    record("Mixin chain R108Mixin->R107Mixin and R97Mixin->R108Mixin; round97 diff only those 4 lines; test_naroth_cli diff only 621->624 and EXPECTED_CLI_TEST_COUNT = 624",
           mixin_ok, json.dumps(payload["chain"]))

    doc = git(["show", f"{HEAD}:collaboration/laptop-coding-cli.md"])
    paragraphs = [p for p in doc.split("\n\n") if "round 108" in p.lower()]
    doc_ok = (
        len(paragraphs) == 1
        and "any" in paragraphs[0].lower()
        and "called" in paragraphs[0].lower()
        and "benchmark" in paragraphs[0].lower()
        and "33 api" in paragraphs[0].lower()
        and "4 cli" in paragraphs[0].lower()
        and "14,897" in paragraphs[0]
        and "test count is in the loader" in paragraphs[0].lower()
        and not re.search(r"\b(?:614|618|621|625)\b", paragraphs[0])
    )
    payload["doc_round108"] = paragraphs[0] if paragraphs else ""
    record("Round 108 note paragraph records the stopword-symbol and subject-picking fixes and keeps the loader test-count pointer (no hard-coded count)",
           doc_ok, (paragraphs[0][:500] if paragraphs else "missing"))

    def run_pkg(target: Path, code: str) -> dict:
        env = {
            **os.environ,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": str(target / "naroth"),
        }
        proc = subprocess.run(
            [sys.executable, "-B", "-c", code],
            cwd=str(target / "naroth"), env=env,
            capture_output=True, text=True, timeout=180, check=False,
        )
        if proc.returncode != 0:
            return {"error": proc.stderr[-3000:]}
        return json.loads(proc.stdout)

    pkg_old = run_pkg(OLD_WT, NS_CODE)
    pkg_new = run_pkg(NEW_WT, NS_CODE)
    exercise = run_pkg(NEW_WT, EXERCISE_CODE)
    payload["package"] = {
        "old": {"public": pkg_old.get("public"), "names_count": len(pkg_old.get("names", []))},
        "new": {"public": pkg_new.get("public"), "names_count": len(pkg_new.get("names", [])),
                "private_new": pkg_new.get("private_new"),
                "moved_from_format": pkg_new.get("moved_from_format"),
                "subject_candidates_in_format": pkg_new.get("subject_candidates_in_format"),
                "forbidden_absent": pkg_new.get("forbidden_absent"),
                "symbol_answer_from_format": pkg_new.get("symbol_answer_from_format"),
                "repo_format_has_capture_stop": pkg_new.get("repo_format_has_capture_stop")},
        "exercise": exercise,
        "relative_import_lines": [line.strip() for line in new_answer_src.splitlines()
                                  if "import symbol_graph" in line],
    }
    expected_moved = sorted([
        "_RUNTIME_LIMIT_RE", "_RUNTIME_WORD_RE", "_RUNTIME_MEASURE_RE",
        "_RUNTIME_DEFINED_RE", "_RUNTIME_CONTEXT_RE", "_runtime_refuses",
        "_mask_paths", "_symbol_candidates", "_RELATION_BOUNDARY_RE",
    ])
    pkg_ok = (
        "error" not in pkg_old and "error" not in pkg_new
        and pkg_old.get("public") == pkg_new.get("public")
        and sorted(pkg_new.get("moved_from_format") or []) == expected_moved
        and sorted(pkg_new.get("forbidden_absent") or []) == [
            "_RUNTIME_LOOKUP_RE", "_RUNTIME_STOP_ID"]
        and pkg_new.get("symbol_answer_from_format") is True
        and pkg_new.get("repo_format_has_capture_stop") is True
        and pkg_new.get("subject_candidates_in_format") is True
        and "error" not in exercise and exercise.get("import_ok") is True
        and all(exercise.get("facts", {}).values())
        and all(line.startswith("from . import symbol_graph")
                for line in payload["package"]["relative_import_lines"])
        and len(payload["package"]["relative_import_lines"]) == 2
    )
    record("Package import works with relative imports; public names unchanged (old == new); 9 runtime and symbol helpers are the same objects as in repo_format; dead runtime-lookup names are absent; 7 routes including profile, is-there and what-does-mean lookups answer on a fixture through the package",
           pkg_ok, json.dumps({
               "public_count": len(pkg_new.get("public", [])),
               "public_same": pkg_old.get("public") == pkg_new.get("public"),
               "moved_from_format": pkg_new.get("moved_from_format"),
               "forbidden_absent": pkg_new.get("forbidden_absent"),
               "symbol_answer_from_format": pkg_new.get("symbol_answer_from_format"),
               "repo_format_has_capture_stop": pkg_new.get("repo_format_has_capture_stop"),
               "subject_candidates_in_format": pkg_new.get("subject_candidates_in_format"),
               "exercise_facts": exercise.get("facts"),
               "relative_import_lines": payload["package"]["relative_import_lines"],
               "error": exercise.get("error") or pkg_new.get("error"),
           }))

    ps = run_pkg(NEW_WT, PS_CODE)
    payload["project_structure"] = ps
    ps_ok = (
        "error" not in ps
        and all(ps.get(rel, {}).get("status") == "ok" for rel in (
            "naroth_cli/repo_answers.py", "naroth_cli/repo_scan.py",
            "naroth_cli/repo_format.py", "naroth_cli/chat.py",
            "tests/cli_phase2_round103_tests.py",
            "tests/cli_phase2_round104_tests.py",
            "tests/cli_phase2_round105_tests.py",
            "tests/cli_phase2_round106_tests.py",
            "tests/cli_phase2_round107_tests.py",
            "tests/cli_phase2_round108_tests.py"))
        and ps.get("naroth_cli/native_planner.py", {}).get("status") == "unsupported"
        and "AST node limit exceeded" in str(
            ps.get("naroth_cli/native_planner.py", {}).get("message"))
    )
    record("project_structure accepts repo_answers.py, repo_scan.py, repo_format.py, chat.py and the round103/104/105/106/107/108 test files; native_planner.py is still rejected",
           ps_ok, json.dumps(ps))

    payload["worktree_clean_after"] = {
        "new": git_wt(["status", "--porcelain"], NEW_WT) == "",
        "old": git_wt(["status", "--porcelain"], OLD_WT) == "",
    }
    record("Worktrees still clean after all probes",
           all(payload["worktree_clean_after"].values()),
           json.dumps(payload["worktree_clean_after"]))

    passed = sum(1 for item in CHECKS if item["status"] == "PASS")
    failed = sum(1 for item in CHECKS if item["status"] == "FAIL")
    limits = sum(1 for item in CHECKS if item["status"] == "LIMIT")
    out = {
        "head": HEAD, "parent": PARENT,
        "summary": {"total": len(CHECKS), "pass": passed, "fail": failed,
                    "limit": limits},
        "checks": CHECKS,
        "data": payload,
    }
    (HERE / "round108_hygiene.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("HYGIENE SUMMARY", passed, "PASS", failed, "FAIL", limits, "LIMIT")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
