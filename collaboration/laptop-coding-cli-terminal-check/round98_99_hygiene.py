#!/usr/bin/env python3
"""Static hygiene checks for the Round 98/99 changes on 1c64efd.

Checks exact changed files per commit, test files, mixin chain, loader counts,
chat.py hash and AST node counts, gap_discovery hash, and doc paragraphs.
Writes round98_99_hygiene.json. Read-only.
"""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
WORKSPACE = Path("/workspace/chats/24405f955b5fb00969b70bc2")
HEAD = "1c64efd22d09567d406cbcfe2d991a13e36972be"
PARENT = "2ceb8aefaccc010dc16660b45298a90bf93007c4"
R98 = "feaf83f5"
R99 = "dc6e85bc"
NEW_WT = Path("/tmp/naroth-cli-head-r98-24405f95")
OLD_WT = Path("/tmp/naroth-cli-old-r97-24405f95")
EXPECTED_GAP_SHA = "5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5"

CHECKS: list[dict] = []


def record(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append({"name": name, "status": "PASS" if ok else "FAIL",
                   "detail": str(detail)[:4000]})


def git(args: list[str], cwd: Path = WORKSPACE, binary: bool = False):
    proc = subprocess.run(
        ["git", "-c", "safe.directory=*", "-C", str(cwd), *args],
        capture_output=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode("utf-8", "replace").strip())
    if binary:
        return proc.stdout
    return proc.stdout.decode("utf-8", "replace")


def git_text(args: list[str], cwd: Path = WORKSPACE) -> str:
    return git(args, cwd).strip()


def name_status(a: str, b: str) -> dict:
    out = {}
    for line in git(["diff", "--name-status", a, b]).splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            out[parts[-1]] = parts[0]
    return out


def numstat(a: str, b: str) -> list[dict]:
    rows = []
    for line in git(["diff", "--numstat", a, b]).splitlines():
        added, deleted, path = line.split("\t", 2)
        rows.append({"path": path, "added": added, "deleted": deleted})
    return rows


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_commit(commit: str, path: str) -> str:
    data = git(["show", f"{commit}:{path}"], binary=True)
    return hashlib.sha256(data).hexdigest()


def nodes_commit(commit: str, path: str) -> int:
    data = git(["show", f"{commit}:{path}"], binary=True).decode("utf-8")
    return sum(1 for _ in ast.walk(ast.parse(data)))


def main() -> int:
    payload: dict = {
        "head": HEAD,
        "parent": PARENT,
        "round98": R98,
        "round99": R99,
        "worktree_heads": {
            "new": git_text(["rev-parse", "HEAD"], NEW_WT),
            "old": git_text(["rev-parse", "HEAD"], OLD_WT),
        },
        "worktree_clean": {
            "new": git_text(["status", "--porcelain"], NEW_WT) == "",
            "old": git_text(["status", "--porcelain"], OLD_WT) == "",
        },
    }
    record("Worktrees at exact old/new heads and clean",
           payload["worktree_heads"] == {"new": HEAD, "old": PARENT}
           and all(payload["worktree_clean"].values()),
           json.dumps(payload["worktree_heads"]) + " " + json.dumps(payload["worktree_clean"]))

    # Commit chain.
    chain = [line.split()[0] for line in git(
        ["rev-list", "--reverse", f"{PARENT}..{HEAD}"]).splitlines()]
    payload["commit_chain"] = [
        {"commit": c, "subject": git_text(["show", "-s", "--format=%s", c])}
        for c in chain
    ]
    record("Commit chain is feaf83f5 -> dc6e85bc -> 1c64efd2",
           [c[:8] for c in chain] == [R98, R99, HEAD[:8]],
           json.dumps(payload["commit_chain"]))

    per_commit = {
        "round98_feaf83f5": name_status(PARENT, R98),
        "round99_dc6e85bc": name_status(R98, R99),
        "round99_fix_1c64efd2": name_status(R99, HEAD),
        "total": name_status(PARENT, HEAD),
    }
    payload["changed_files_per_commit"] = per_commit
    payload["numstat_total"] = numstat(PARENT, HEAD)
    expected_total = {
        "collaboration/laptop-coding-cli.md": "M",
        "naroth/naroth_cli/repo_answers.py": "M",
        "naroth/naroth_cli/session_resume.py": "M",
        "naroth/naroth_cli/symbol_graph.py": "M",
        "naroth/naroth_cli/talk.py": "M",
        "naroth/tests/cli_phase2_round97_tests.py": "M",
        "naroth/tests/cli_phase2_round98_tests.py": "A",
        "naroth/tests/cli_phase2_round99_tests.py": "A",
        "naroth/tests/test_naroth_cli.py": "M",
    }
    record("Total changed file set matches the two claimed rounds (9 files)",
           per_commit["total"] == expected_total,
           json.dumps(per_commit["total"]))
    product_py = sorted(
        path for path in per_commit["total"]
        if path.startswith("naroth/naroth_cli/") and path.endswith(".py")
    )
    payload["product_python_changed"] = product_py
    record("Product Python changes are repo_answers, session_resume, symbol_graph, talk (chat.py net none)",
           product_py == [
               "naroth/naroth_cli/repo_answers.py",
               "naroth/naroth_cli/session_resume.py",
               "naroth/naroth_cli/symbol_graph.py",
               "naroth/naroth_cli/talk.py",
           ],
           json.dumps(product_py))
    record("Round 98 changed repo_answers, symbol_graph, doc, round97 test base, new round98 tests, test count",
           set(per_commit["round98_feaf83f5"]) == {
               "collaboration/laptop-coding-cli.md",
               "naroth/naroth_cli/repo_answers.py",
               "naroth/naroth_cli/symbol_graph.py",
               "naroth/tests/cli_phase2_round97_tests.py",
               "naroth/tests/cli_phase2_round98_tests.py",
               "naroth/tests/test_naroth_cli.py",
           },
           json.dumps(per_commit["round98_feaf83f5"]))
    record("Round 99 changed chat, repo_answers, session_resume, talk, doc, test base, new round99 tests, count",
           set(per_commit["round99_dc6e85bc"]) == {
               "collaboration/laptop-coding-cli.md",
               "naroth/naroth_cli/chat.py",
               "naroth/naroth_cli/repo_answers.py",
               "naroth/naroth_cli/session_resume.py",
               "naroth/naroth_cli/talk.py",
               "naroth/tests/cli_phase2_round97_tests.py",
               "naroth/tests/cli_phase2_round99_tests.py",
               "naroth/tests/test_naroth_cli.py",
           },
           json.dumps(per_commit["round99_dc6e85bc"]))
    record("Round 99 fix changed only chat, repo_answers, session_resume, talk",
           set(per_commit["round99_fix_1c64efd2"]) == {
               "naroth/naroth_cli/chat.py",
               "naroth/naroth_cli/repo_answers.py",
               "naroth/naroth_cli/session_resume.py",
               "naroth/naroth_cli/talk.py",
           },
           json.dumps(per_commit["round99_fix_1c64efd2"]))

    # chat.py unchanged from feaf83f5 and node counts.
    chat_hashes = {
        c: git_text(["rev-parse", f"{c}:naroth/naroth_cli/chat.py"])
        for c in (PARENT, R98, R99, HEAD)
    }
    chat_nodes = {
        c: nodes_commit(c, "naroth/naroth_cli/chat.py")
        for c in (PARENT, R98, R99, HEAD)
    }
    payload["chat_py"] = {"hashes": chat_hashes, "ast_nodes": chat_nodes}
    record("chat.py unchanged from feaf83f5 (same blob hash)",
           chat_hashes[R98] == chat_hashes[HEAD]
           and chat_hashes[PARENT] == chat_hashes[HEAD],
           json.dumps(chat_hashes))
    record("chat.py holds 15,988 AST nodes at head (12 below 16,000)",
           chat_nodes[HEAD] == 15988,
           json.dumps(chat_nodes))
    payload["chat_py_round99_temp_nodes"] = chat_nodes[R99]

    # test_naroth_cli.py size and EXPECTED count per commit.
    sizes = {
        "new": (NEW_WT / "naroth/tests/test_naroth_cli.py").stat().st_size,
        "old": (OLD_WT / "naroth/tests/test_naroth_cli.py").stat().st_size,
    }
    payload["test_naroth_cli_size"] = sizes
    record("test_naroth_cli.py stays 1,048,556 bytes on both heads",
           sizes["new"] == 1048556 and sizes["old"] == 1048556,
           json.dumps(sizes))
    expected_counts = {}
    for c in (PARENT, R98, R99, HEAD):
        text = git_text(["show", f"{c}:naroth/tests/test_naroth_cli.py"])
        match = re.search(r"EXPECTED_CLI_TEST_COUNT\s*=\s*(\d+)", text)
        expected_counts[c] = int(match.group(1)) if match else None
    payload["expected_cli_test_count"] = expected_counts
    record("EXPECTED_CLI_TEST_COUNT goes 577 -> 585 -> 596",
           expected_counts == {PARENT: 577, R98: 585, R99: 596, HEAD: 596},
           json.dumps(expected_counts))
    expected_diff = [
        line for line in git(["diff", "-U0", PARENT, HEAD,
                              "--", "naroth/tests/test_naroth_cli.py"]).splitlines()
        if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))
    ]
    payload["test_naroth_cli_diff_lines"] = expected_diff
    record("test_naroth_cli.py diff is only the EXPECTED_CLI_TEST_COUNT line",
           len(expected_diff) == 2
           and "EXPECTED_CLI_TEST_COUNT = 577" in expected_diff[0] + expected_diff[1]
           and "EXPECTED_CLI_TEST_COUNT = 596" in expected_diff[0] + expected_diff[1],
           json.dumps(expected_diff))

    # round97 test diff only chain import/base.
    r97_per_commit = {}
    for label, a, b in (
        ("round98", PARENT, R98), ("round99", R98, R99), ("fix", R99, HEAD)
    ):
        lines = [
            line for line in git(["diff", "-U0", a, b,
                                  "--", "naroth/tests/cli_phase2_round97_tests.py"]).splitlines()
            if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))
        ]
        r97_per_commit[label] = lines
    payload["round97_test_diff"] = r97_per_commit
    record("Round 98 changed only round97 test mixin import/base",
           len(r97_per_commit["round98"]) == 4
           and all(("R96Mixin" in line or "R98Mixin" in line)
                   for line in r97_per_commit["round98"]),
           json.dumps(r97_per_commit["round98"]))
    record("Round 99 changed only round97 test mixin import/base",
           len(r97_per_commit["round99"]) == 4
           and all(("R98Mixin" in line or "R99Mixin" in line)
                   for line in r97_per_commit["round99"]),
           json.dumps(r97_per_commit["round99"]))
    record("Round 99 fix did not touch tests",
           r97_per_commit["fix"] == [],
           json.dumps(r97_per_commit["fix"]))

    # Every other test file identical between old and head.
    tests_changed = []
    for path in sorted((NEW_WT / "naroth/tests").glob("*.py")):
        old_path = OLD_WT / "naroth/tests" / path.name
        if not old_path.exists():
            tests_changed.append((path.name, "ADDED", None))
        elif sha256_file(path) != sha256_file(old_path):
            tests_changed.append((path.name, "MODIFIED", None))
    for path in sorted((OLD_WT / "naroth/tests").glob("*.py")):
        if not (NEW_WT / "naroth/tests" / path.name).exists():
            tests_changed.append((path.name, "DELETED", None))
    payload["tests_changed_old_to_head"] = tests_changed
    record("Only round97 test (base), new round98/99 tests, and test_naroth_cli differ in tests/",
           tests_changed == [
               ("cli_phase2_round97_tests.py", "MODIFIED", None),
               ("cli_phase2_round98_tests.py", "ADDED", None),
               ("cli_phase2_round99_tests.py", "ADDED", None),
               ("test_naroth_cli.py", "MODIFIED", None),
           ],
           json.dumps(tests_changed))

    # Mixin chain and test counts in files.
    mixin_info = {}
    for filename in ("cli_phase2_round96_tests.py", "cli_phase2_round98_tests.py",
                     "cli_phase2_round99_tests.py", "cli_phase2_round97_tests.py",
                     "cli_phase2_round95_tests.py"):
        text = (NEW_WT / "naroth/tests" / filename).read_text(encoding="utf-8")
        tree = ast.parse(text)
        classes = {}
        methods = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                bases = [ast.unparse(base) for base in node.bases]
                classes[node.name] = bases
                if node.name in ("R98Mixin", "R99Mixin"):
                    methods = [
                        child.name for child in node.body
                        if isinstance(child, ast.FunctionDef) and child.name.startswith("test_")
                    ]
        imports = [
            ast.unparse(node) for node in tree.body
            if isinstance(node, (ast.Import, ast.ImportFrom))
        ]
        mixin_info[filename] = {
            "classes": classes,
            "test_methods": methods,
            "test_method_count": len(methods),
            "imports": imports,
            "has_skip": bool(re.search(r"unittest\.skip|@skip|skipTest|expectedFailure", text)),
            "has_network_words": bool(re.search(
                r"\b(?:requests|urllib|httpx|socket|curl|wget)\b"
                r"|\bapi[_-]?key\s*[=:]|\bsecret\s*[=:]",
                text, re.I)),
        }
    payload["mixin_info"] = mixin_info
    chain_ok = (
        mixin_info["cli_phase2_round96_tests.py"]["classes"].get("R96Mixin") == []
        and mixin_info["cli_phase2_round98_tests.py"]["classes"].get("R98Mixin") == ["R96Mixin"]
        and mixin_info["cli_phase2_round99_tests.py"]["classes"].get("R99Mixin") == ["R98Mixin"]
        and mixin_info["cli_phase2_round97_tests.py"]["classes"].get("R97Mixin") == ["R99Mixin"]
        and mixin_info["cli_phase2_round95_tests.py"]["classes"].get("R95Mixin") == ["R97Mixin"]
    )
    record("Mixin chain R95 -> R97 -> R99 -> R98 -> R96 matches the claim",
           chain_ok,
           json.dumps({k: v["classes"] for k, v in mixin_info.items()}))
    record("Round 98 file has 8 tests and Round 99 file has 11 tests",
           mixin_info["cli_phase2_round98_tests.py"]["test_method_count"] == 8
           and mixin_info["cli_phase2_round99_tests.py"]["test_method_count"] == 11,
           f"r98={mixin_info['cli_phase2_round98_tests.py']['test_method_count']} "
           f"r99={mixin_info['cli_phase2_round99_tests.py']['test_method_count']}")
    record("New test files have no skip decorators and only local/stdlib imports",
           not any(info["has_skip"] or info["has_network_words"]
                   for name, info in mixin_info.items()
                   if name in ("cli_phase2_round98_tests.py", "cli_phase2_round99_tests.py")),
           json.dumps({
               name: {"imports": info["imports"], "skip": info["has_skip"],
                      "networds": info["has_network_words"]}
               for name, info in mixin_info.items()
               if name in ("cli_phase2_round98_tests.py", "cli_phase2_round99_tests.py")
           }))

    # New test files absent on old head, present on head.
    old_has_r98 = subprocess.run(
        ["git", "-c", "safe.directory=*", "-C", str(WORKSPACE),
         "cat-file", "-e", f"{PARENT}:naroth/tests/cli_phase2_round98_tests.py"],
        capture_output=True, check=False,
    ).returncode == 0
    old_has_r99 = subprocess.run(
        ["git", "-c", "safe.directory=*", "-C", str(WORKSPACE),
         "cat-file", "-e", f"{PARENT}:naroth/tests/cli_phase2_round99_tests.py"],
        capture_output=True, check=False,
    ).returncode == 0
    record("Round 98 and 99 test files did not exist at 2ceb8aef",
           not old_has_r98 and not old_has_r99,
           f"old_has_r98={old_has_r98} old_has_r99={old_has_r99}")

    # gap_discovery.py SHA.
    gap_old = sha256_commit(PARENT, "naroth/naroth_cli/gap_discovery.py")
    gap_head = sha256_commit(HEAD, "naroth/naroth_cli/gap_discovery.py")
    payload["gap_discovery_sha256"] = {"old": gap_old, "head": gap_head,
                                       "expected": EXPECTED_GAP_SHA}
    record("gap_discovery.py stays byte-identical to the expected SHA-256",
           gap_old == gap_head == EXPECTED_GAP_SHA,
           json.dumps(payload["gap_discovery_sha256"]))

    # Round 98/99 doc paragraphs.
    doc = (NEW_WT / "collaboration/laptop-coding-cli.md").read_text(encoding="utf-8")
    paragraphs = {
        "round98": next((line for line in doc.splitlines()
                         if line.startswith("On December 23, 2026, round 98")), ""),
        "round99": next((line for line in doc.splitlines()
                         if line.startswith("On December 24, 2026, round 99")), ""),
    }
    payload["doc_paragraphs"] = paragraphs
    r98_tokens = (
        "who calls", "which file calls", "repo_call_sites", "direct call",
        "reference-only use", "string-only use", "unresolved indirect use",
        "ambiguous", "zero callers", "MAX", "`gap_discovery.py` stays byte-identical",
        "(test count: see the loader)",
    )
    r99_tokens = (
        "Where is it called?", "Who calls it?", "Where is this function called?",
        "Who calls that one?", "repo_call_sites", "/level", "/new",
        "honest refusal", "same-name", "MAX", "`gap_discovery.py` stays byte-identical",
        "rounds 73 to 98 are unchanged", "(test count: see the loader)",
    )
    record("Round 98 doc paragraph has the claimed tokens and no hard test count",
           all(token in paragraphs["round98"] for token in r98_tokens)
           and not re.search(r"\b(?:577|585|596)\b", paragraphs["round98"]),
           paragraphs["round98"][-500:])
    record("Round 99 doc paragraph has the claimed tokens and no hard test count",
           all(token in paragraphs["round99"] for token in r99_tokens)
           and not re.search(r"\b(?:577|585|596)\b", paragraphs["round99"]),
           paragraphs["round99"][-500:])
    record("Doc paragraph dates match (round 98 Dec 23, round 99 Dec 24)",
           paragraphs["round98"].startswith("On December 23, 2026, round 98")
           and paragraphs["round99"].startswith("On December 24, 2026, round 99"),
           "dates present")

    # Round 99 wrap-up claim: chat.py unchanged from feaf83f5; cleared in talk/session_resume.
    talk_text = (NEW_WT / "naroth/naroth_cli/talk.py").read_text(encoding="utf-8")
    resume_text = (NEW_WT / "naroth/naroth_cli/session_resume.py").read_text(encoding="utf-8")
    chat_text = (NEW_WT / "naroth/naroth_cli/chat.py").read_text(encoding="utf-8")
    payload["topic_reset_locations"] = {
        "talk.py": talk_text.count("_repo_topic_reset"),
        "session_resume.py": resume_text.count("_repo_topic_reset"),
        "chat.py": chat_text.count("_repo_topic_reset"),
    }
    record("Pronoun topic reset lives in talk.py and session_resume.py, not chat.py",
           payload["topic_reset_locations"]["talk.py"] >= 3
           and payload["topic_reset_locations"]["session_resume.py"] == 3
           and payload["topic_reset_locations"]["chat.py"] == 0,
           json.dumps(payload["topic_reset_locations"]))

    payload["checks"] = CHECKS
    passed = sum(1 for item in CHECKS if item["status"] == "PASS")
    failed = sum(1 for item in CHECKS if item["status"] == "FAIL")
    payload["summary"] = {"total": len(CHECKS), "pass": passed, "fail": failed}
    (HERE / "round98_99_hygiene.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    for item in CHECKS:
        print(item["status"], item["name"], "-", item["detail"][:300])
    print("SUMMARY", passed, "PASS", failed, "FAIL")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
