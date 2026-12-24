#!/usr/bin/env python3
"""Static hygiene checks for the Round 100 change on 392c1e5.

Checks exact changed files, test files, mixin chain, loader count, chat.py
and repo_answers.py hashes/nodes, gap_discovery hash, doc paragraph, and
unchanged test files. Writes round100_hygiene.json. Read-only.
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
HEAD = "392c1e5b57b62da18eedd8ca432e52113e33901c"
PARENT = "1c64efd22d09567d406cbcfe2d991a13e36972be"
NEW_WT = Path("/tmp/naroth-cli-head-r100-24405f95")
OLD_WT = Path("/tmp/naroth-cli-old-r100-24405f95")
EXPECTED_GAP_SHA = "5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5"
CHAT_HASH = "d3beda262e29aff78e4fa566f88b10933a53b341"

EXPECTED_FILES = {
    "collaboration/laptop-coding-cli.md": "M",
    "naroth/naroth_cli/repo_answers.py": "M",
    "naroth/naroth_cli/symbol_graph.py": "M",
    "naroth/tests/cli_phase2_round100_tests.py": "A",
    "naroth/tests/cli_phase2_round97_tests.py": "M",
    "naroth/tests/test_naroth_cli.py": "M",
}
TEST_METHODS = [
    "test_round100_same_name_across_level_change_resolves_newer_file",
    "test_round100_same_name_across_repo_change_resolves_newer_file",
    "test_round100_file_answer_does_not_set_or_keep_function_topic",
    "test_round100_readme_answer_does_not_set_or_keep_function_topic",
    "test_round100_doctest_string_only_use_named",
    "test_round100_bare_callers_and_calls_to_routing",
    "test_round100_old_path_question_unchanged",
]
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


def blob_hash(commit: str, path: str) -> str:
    data = git(["show", f"{commit}:{path}"], binary=True)
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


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
           json.dumps(payload["worktree_heads"]) + " "
           + json.dumps(payload["worktree_clean"]))

    chain = git(["rev-list", "--reverse", f"{PARENT}..{HEAD}"]).split()
    payload["commit_chain"] = chain
    record("Head is one commit whose parent is 1c64efd",
           chain == [HEAD] and git_text(["rev-parse", f"{HEAD}^"]) == PARENT,
           f"chain={chain} parent={git_text(['rev-parse', f'{HEAD}^'])}")

    changed = name_status(PARENT, HEAD)
    payload["changed_files"] = changed
    record("Only the 6 claimed files changed",
           changed == EXPECTED_FILES,
           json.dumps(changed))

    # Round 100 test file: 7 methods, no skips, stdlib/local imports only.
    test_text = git(["show", f"{HEAD}:naroth/tests/cli_phase2_round100_tests.py"])
    methods = re.findall(r"^\s+def (test_[A-Za-z0-9_]+)\(", test_text, re.M)
    payload["round100_test_methods"] = methods
    record("Round 100 test file has exactly the 7 claimed tests",
           methods == TEST_METHODS,
           f"methods={methods}")
    skip_hits = re.findall(r"\b(?:skipTest|skipIf|skipUnless|expectedFailure|unittest\.skip)\b",
                           test_text)
    payload["skip_hits"] = skip_hits
    record("Round 100 test file has no skips", not skip_hits, f"hits={skip_hits}")
    imports = []
    for line in test_text.splitlines():
        if line.startswith("import ") or line.startswith("from "):
            imports.append(line.strip())
    payload["round100_imports"] = imports
    allowed_prefixes = ("from __future__", "import json", "import os", "import shutil",
                        "import subprocess", "import sys", "import tempfile", "import unittest",
                        "from pathlib import Path", "from unittest import mock",
                        "from naroth_cli", "from tests.")
    record("Round 100 test imports are stdlib/local only",
           all(any(line.startswith(prefix) for prefix in allowed_prefixes)
               for line in imports),
           json.dumps(imports))

    # Mixin chain and test count declaration.
    r97 = git(["show", f"{HEAD}:naroth/tests/cli_phase2_round97_tests.py"])
    r100 = test_text
    cls_lines = {
        "round97": re.findall(r"^class (R\d+Mixin)\((\w+)\):", r97, re.M),
        "round100": re.findall(r"^class (R\d+Mixin)\((\w+)\):", r100, re.M),
    }
    payload["mixin_classes"] = cls_lines
    record("Chain links are R97Mixin(R100Mixin) and R100Mixin(R99Mixin)",
           cls_lines == {"round97": [("R97Mixin", "R100Mixin")],
                         "round100": [("R100Mixin", "R99Mixin")]},
           json.dumps(cls_lines))

    expected = git(["show", f"{HEAD}:naroth/tests/test_naroth_cli.py"])
    old_expected = git(["show", f"{PARENT}:naroth/tests/test_naroth_cli.py"])
    m_new = re.search(r"^EXPECTED_CLI_TEST_COUNT = (\d+)$", expected, re.M)
    m_old = re.search(r"^EXPECTED_CLI_TEST_COUNT = (\d+)$", old_expected, re.M)
    payload["expected_cli_test_count"] = {
        "new": int(m_new.group(1)) if m_new else None,
        "old": int(m_old.group(1)) if m_old else None,
    }
    record("EXPECTED_CLI_TEST_COUNT moved 596 -> 603",
           payload["expected_cli_test_count"] == {"new": 603, "old": 596},
           json.dumps(payload["expected_cli_test_count"]))

    new_test_bytes = int(git(["cat-file", "-s", f"{HEAD}:naroth/tests/test_naroth_cli.py"]).strip())
    old_test_bytes = int(git(["cat-file", "-s", f"{PARENT}:naroth/tests/test_naroth_cli.py"]).strip())
    payload["test_naroth_cli_bytes"] = {"new": new_test_bytes, "old": old_test_bytes,
                                        "limit": 1048576,
                                        "margin": 1048576 - new_test_bytes}
    record("test_naroth_cli.py stays 1,048,556 bytes (20 B below 1 MiB)",
           new_test_bytes == 1048556 and old_test_bytes == 1048556,
           json.dumps(payload["test_naroth_cli_bytes"]))

    test_diff = git(["diff", PARENT, HEAD, "--",
                     "naroth/tests/cli_phase2_round97_tests.py",
                     "naroth/tests/test_naroth_cli.py"]).splitlines()
    plus = [line for line in test_diff if line.startswith("+") and not line.startswith("+++")]
    minus = [line for line in test_diff if line.startswith("-") and not line.startswith("---")]
    payload["test_file_diff_changed_lines"] = {"plus": plus, "minus": minus}
    record("Round 97 and test_naroth_cli diffs are only chain/count lines",
           plus == [
               "+from tests.cli_phase2_round100_tests import R100Mixin",
               "+class R97Mixin(R100Mixin):",
               "+EXPECTED_CLI_TEST_COUNT = 603",
           ]
           and minus == [
               "-from tests.cli_phase2_round99_tests import R99Mixin",
               "-class R97Mixin(R99Mixin):",
               "-EXPECTED_CLI_TEST_COUNT = 596",
           ],
           json.dumps({"plus": plus, "minus": minus}))

    # Every other test file under naroth/tests is byte-identical.
    old_files = {
        line.split("\t")[1]
        for line in git(["ls-tree", "-r", PARENT, "naroth/tests"]).splitlines()
    }
    new_files = {
        line.split("\t")[1]
        for line in git(["ls-tree", "-r", HEAD, "naroth/tests"]).splitlines()
    }
    # Compare blob IDs with a single ls-tree map.
    def tree_map(commit: str) -> dict[str, str]:
        out = {}
        for line in git(["ls-tree", "-r", commit, "naroth/tests"]).splitlines():
            meta, path = line.split("\t", 1)
            out[path] = meta.split()[2]
        return out
    old_map, new_map = tree_map(PARENT), tree_map(HEAD)
    differing = sorted(path for path in sorted(set(old_map) | set(new_map))
                       if old_map.get(path) != new_map.get(path))
    payload["test_files_differing"] = differing
    record("Only round100 added, round97 and test_naroth_cli tests changed; all other tests identical",
           differing == [
               "naroth/tests/cli_phase2_round100_tests.py",
               "naroth/tests/cli_phase2_round97_tests.py",
               "naroth/tests/test_naroth_cli.py",
           ]
           and "naroth/tests/cli_phase2_round100_tests.py" in new_map
           and "naroth/tests/cli_phase2_round100_tests.py" not in old_map,
           json.dumps(differing))

    # gap_discovery unchanged; hashes/nodes for chat.py and repo_answers.py.
    payload["gap_discovery_sha"] = {
        "old": sha256_commit(PARENT, "naroth/naroth_cli/gap_discovery.py"),
        "new": sha256_commit(HEAD, "naroth/naroth_cli/gap_discovery.py"),
        "expected": EXPECTED_GAP_SHA,
    }
    record("gap_discovery.py SHA-256 matches expected on both heads",
           payload["gap_discovery_sha"]["old"] == EXPECTED_GAP_SHA
           and payload["gap_discovery_sha"]["new"] == EXPECTED_GAP_SHA,
           json.dumps(payload["gap_discovery_sha"]))

    chat_hashes = {commit: blob_hash(commit, "naroth/naroth_cli/chat.py")
                   for commit in (PARENT, HEAD)}
    payload["chat_py_hashes"] = chat_hashes
    record("chat.py blob hash unchanged from 1c64efd (d3beda26...)",
           all(value == CHAT_HASH for value in chat_hashes.values()),
           json.dumps(chat_hashes))

    nodes = {
        "chat_old": nodes_commit(PARENT, "naroth/naroth_cli/chat.py"),
        "chat_new": nodes_commit(HEAD, "naroth/naroth_cli/chat.py"),
        "repo_answers_old": nodes_commit(PARENT, "naroth/naroth_cli/repo_answers.py"),
        "repo_answers_new": nodes_commit(HEAD, "naroth/naroth_cli/repo_answers.py"),
        "symbol_graph_old": nodes_commit(PARENT, "naroth/naroth_cli/symbol_graph.py"),
        "symbol_graph_new": nodes_commit(HEAD, "naroth/naroth_cli/symbol_graph.py"),
        "limit": 16000,
    }
    payload["ast_nodes"] = nodes
    record("chat.py stays 15,988 AST nodes (12 below 16,000)",
           nodes["chat_old"] == nodes["chat_new"] == 15988,
           json.dumps(nodes))
    record("repo_answers.py nodes +60 to 25,430 (still over 16,000)",
           nodes["repo_answers_new"] == 25430
           and nodes["repo_answers_new"] - nodes["repo_answers_old"] == 60,
           json.dumps(nodes))

    # Doc paragraph.
    doc = git(["show", f"{HEAD}:collaboration/laptop-coding-cli.md"])
    tokens = [
        "On December 24, 2026, round 100 closed two narrow pronoun-memory leaks",
        ">>> eclipse()",
        "callers of zephyr",
        "calls to zephyr",
        "test count: see the loader",
    ]
    paragraph = doc.rstrip().splitlines()[-1]
    payload["doc_tokens"] = {token: token in paragraph for token in tokens}
    # The only 603 in the file is the old "repo_answers.py 603 lines" text,
    # unchanged from the parent; the new paragraph still points at the loader.
    payload["doc_has_603_in_round100_paragraph"] = "603" in paragraph
    old_doc = git(["show", f"{PARENT}:collaboration/laptop-coding-cli.md"])
    payload["doc_603_old_count"] = old_doc.count("603")
    payload["doc_603_new_count"] = doc.count("603")
    record("Round 100 doc paragraph has claimed tokens and no hard-coded test count",
           all(payload["doc_tokens"].values())
           and not payload["doc_has_603_in_round100_paragraph"]
           and payload["doc_603_old_count"] == payload["doc_603_new_count"] == 1,
           json.dumps({"tokens": payload["doc_tokens"],
                       "has_603_in_round100_paragraph": payload["doc_has_603_in_round100_paragraph"],
                       "603_old": payload["doc_603_old_count"],
                       "603_new": payload["doc_603_new_count"]}))

    passed = sum(1 for item in CHECKS if item["status"] == "PASS")
    failed = sum(1 for item in CHECKS if item["status"] == "FAIL")
    payload["summary"] = {"total": len(CHECKS), "pass": passed, "fail": failed}
    payload["checks"] = CHECKS
    (HERE / "round100_hygiene.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    for item in CHECKS:
        print(item["status"], item["name"], item["detail"][:300])
    print("SUMMARY", passed, "PASS", failed, "FAIL")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
