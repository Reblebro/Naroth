#!/usr/bin/env python3
"""Static hygiene checks for the Round 101 change on a33dec39.

Checks exact commits, changed files, test files, mixin chain, chat.py and
repo_answers.py hashes/nodes, gap_discovery hash, doc paragraph, and unchanged
test files. Writes round101_hygiene.json. Read-only.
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
HEAD = "a33dec3927a8c30896c397029fea4cc7c12b9838"
PARENT = "4cf5a84b25acb50e8d36b63e35a246d61ebba43c"
BASE = "392c1e5b57b62da18eedd8ca432e52113e33901c"
OLD100 = "1c64efd22d09567d406cbcfe2d991a13e36972be"
NEW_WT = Path("/tmp/naroth-cli-head-r101-24405f95")
OLD_WT = Path("/tmp/naroth-cli-old-r101-24405f95")
R100_WT = Path("/tmp/naroth-cli-head-r100-24405f95")
R100_OLD_WT = Path("/tmp/naroth-cli-old-r100-24405f95")
EXPECTED_GAP_SHA = "5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5"

EXPECTED_FILES = {
    "collaboration/laptop-coding-cli.md": "M",
    "naroth/naroth_cli/chat.py": "M",
    "naroth/naroth_cli/talk.py": "M",
    "naroth/tests/cli_phase2_round101_tests.py": "A",
    "naroth/tests/cli_phase2_round97_tests.py": "M",
    "naroth/tests/test_naroth_cli.py": "M",
}
TEST_METHODS = [
    "test_round101_level_round_trip_clears_pronoun_topic",
    "test_round101_same_repo_twice_clears_pronoun_topic",
    "test_round101_repo_round_trip_clears_pronoun_topic",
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
        "base": BASE,
        "old100": OLD100,
        "worktree_heads": {
            "new": git_text(["rev-parse", "HEAD"], NEW_WT),
            "parent": git_text(["rev-parse", "HEAD"], OLD_WT),
            "r100": git_text(["rev-parse", "HEAD"], R100_WT),
            "old100": git_text(["rev-parse", "HEAD"], R100_OLD_WT),
        },
        "worktree_clean": {
            "new": git_text(["status", "--porcelain"], NEW_WT) == "",
            "parent": git_text(["status", "--porcelain"], OLD_WT) == "",
            "r100": git_text(["status", "--porcelain"], R100_WT) == "",
            "old100": git_text(["status", "--porcelain"], R100_OLD_WT) == "",
        },
    }
    record("Worktrees at exact heads and clean",
           payload["worktree_heads"] == {
               "new": HEAD, "parent": PARENT, "r100": BASE, "old100": OLD100}
           and all(payload["worktree_clean"].values()),
           json.dumps(payload["worktree_heads"]) + " "
           + json.dumps(payload["worktree_clean"]))

    chain = git(["rev-list", "--reverse", f"{BASE}..{HEAD}"]).split()
    payload["commit_chain"] = chain
    payload["parents"] = {
        "head": git_text(["rev-parse", f"{HEAD}^"]),
        "parent": git_text(["rev-parse", f"{PARENT}^"]),
    }
    record("Two commits a33dec -> 4cf5a84 -> 392c1e5",
           chain == [PARENT, HEAD]
           and payload["parents"] == {"head": PARENT, "parent": BASE},
           json.dumps({"chain": chain, "parents": payload["parents"]}))

    changed = name_status(BASE, HEAD)
    payload["changed_files"] = changed
    record("Only the 6 claimed files changed from 392c1e5 to a33dec",
           changed == EXPECTED_FILES,
           json.dumps(changed))

    first_changed = name_status(BASE, PARENT)
    second_changed = name_status(PARENT, HEAD)
    payload["first_commit_changed"] = first_changed
    payload["second_commit_changed"] = second_changed
    record("First commit changes the 6 files; second commit changes only chat.py",
           first_changed == EXPECTED_FILES
           and second_changed == {"naroth/naroth_cli/chat.py": "M"},
           json.dumps({"first": first_changed, "second": second_changed}))

    # Round 101 test file: 3 methods, no skips, stdlib/local imports only.
    test_text = git(["show", f"{HEAD}:naroth/tests/cli_phase2_round101_tests.py"])
    methods = re.findall(r"^\s+def (test_[A-Za-z0-9_]+)\(", test_text, re.M)
    payload["round101_test_methods"] = methods
    record("Round 101 test file has exactly the 3 claimed tests",
           methods == TEST_METHODS,
           f"methods={methods}")
    skip_hits = re.findall(r"\b(?:skipTest|skipIf|skipUnless|expectedFailure|unittest\.skip)\b",
                           test_text)
    payload["skip_hits"] = skip_hits
    record("Round 101 test file has no skips", not skip_hits, f"hits={skip_hits}")
    imports = []
    for line in test_text.splitlines():
        if line.startswith("import ") or line.startswith("from "):
            imports.append(line.strip())
    payload["round101_imports"] = imports
    allowed_prefixes = ("from __future__", "from naroth_cli", "from tests.")
    record("Round 101 test imports are stdlib/local only",
           all(any(line.startswith(prefix) for prefix in allowed_prefixes)
               for line in imports),
           json.dumps(imports))

    # Mixin chain.
    r97 = git(["show", f"{HEAD}:naroth/tests/cli_phase2_round97_tests.py"])
    r101 = test_text
    cls_lines = {
        "round101": re.findall(r"^class R101Mixin\(([^)]*)\):", r101, re.M),
        "round97": re.findall(r"^class R97Mixin\(([^)]*)\):", r97, re.M),
        "r97_import": re.findall(
            r"^from tests\.cli_phase2_round101_tests import (\S+)", r97, re.M),
    }
    payload["mixin_chain"] = cls_lines
    record("Round 101 mixin extends R100 and round 97 extends R101",
           cls_lines["round101"] == ["R100Mixin"]
           and cls_lines["round97"] == ["R101Mixin"]
           and cls_lines["r97_import"] == ["R101Mixin"],
           json.dumps(cls_lines))

    # Round 97 test diff and test_naroth_cli diff.
    r97_diff = git(["diff", "--unified=0", BASE, HEAD,
                    "--", "naroth/tests/cli_phase2_round97_tests.py"])
    payload["round97_diff"] = r97_diff
    r97_changed = [line for line in r97_diff.splitlines()
                   if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))]
    record("Round 97 test diff only points at R101Mixin",
           len(r97_changed) == 4
           and all("R100Mixin" in line or "R101Mixin" in line for line in r97_changed),
           json.dumps(r97_changed))

    tnc_diff = git(["diff", "--unified=0", BASE, HEAD,
                    "--", "naroth/tests/test_naroth_cli.py"])
    payload["test_naroth_cli_diff"] = tnc_diff
    tnc_changed = [line for line in tnc_diff.splitlines()
                   if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))]
    record("test_naroth_cli.py diff only updates EXPECTED_CLI_TEST_COUNT 603 -> 606",
           tnc_changed == ["-EXPECTED_CLI_TEST_COUNT = 603",
                           "+EXPECTED_CLI_TEST_COUNT = 606"],
           json.dumps(tnc_changed))
    tnc_bytes = len(git(["show", f"{HEAD}:naroth/tests/test_naroth_cli.py"], binary=True))
    payload["test_naroth_cli_bytes"] = tnc_bytes
    record("test_naroth_cli.py stays 1,048,556 bytes (20 below 1 MiB)",
           tnc_bytes == 1048556, f"bytes={tnc_bytes}")

    # All other tests byte-identical.
    test_files = [line for line in git(["ls-tree", "-r", "--name-only", HEAD,
                                        "naroth/tests"]).splitlines()
                  if line.endswith(".py")]
    changed_tests = {"naroth/tests/cli_phase2_round101_tests.py",
                     "naroth/tests/cli_phase2_round97_tests.py",
                     "naroth/tests/test_naroth_cli.py"}
    differing = []
    for rel in test_files:
        if rel in changed_tests:
            continue
        if blob_hash(BASE, rel) != blob_hash(HEAD, rel):
            differing.append(rel)
    payload["other_test_files_checked"] = len(test_files) - len(changed_tests)
    payload["other_test_files_differing"] = differing
    record("All other test files are byte-identical from 392c1e5",
           not differing,
           f"checked={payload['other_test_files_checked']} differing={differing}")

    gap_sha = {
        "base": sha256_commit(BASE, "naroth/naroth_cli/gap_discovery.py"),
        "head": sha256_commit(HEAD, "naroth/naroth_cli/gap_discovery.py"),
    }
    payload["gap_discovery_sha256"] = gap_sha
    record("gap_discovery.py is byte-identical",
           gap_sha["base"] == gap_sha["head"] == EXPECTED_GAP_SHA,
           json.dumps(gap_sha))

    # Blob hashes and nodes.
    hashes = {
        "repo_answers_base": blob_hash(BASE, "naroth/naroth_cli/repo_answers.py"),
        "repo_answers_head": blob_hash(HEAD, "naroth/naroth_cli/repo_answers.py"),
        "symbol_graph_base": blob_hash(BASE, "naroth/naroth_cli/symbol_graph.py"),
        "symbol_graph_head": blob_hash(HEAD, "naroth/naroth_cli/symbol_graph.py"),
        "chat_base": blob_hash(BASE, "naroth/naroth_cli/chat.py"),
        "chat_parent": blob_hash(PARENT, "naroth/naroth_cli/chat.py"),
        "chat_head": blob_hash(HEAD, "naroth/naroth_cli/chat.py"),
        "talk_base": blob_hash(BASE, "naroth/naroth_cli/talk.py"),
        "talk_head": blob_hash(HEAD, "naroth/naroth_cli/talk.py"),
    }
    payload["blob_hashes"] = hashes
    record("repo_answers.py and symbol_graph.py are byte-identical; talk.py changed",
           hashes["repo_answers_base"] == hashes["repo_answers_head"]
           == "74fb2c913eefcc41514f459b9d5411b0b58ff1d6"
           and hashes["symbol_graph_base"] == hashes["symbol_graph_head"]
           == "253c8177a72bc92a87016e05bdb879e92b069e61"
           and hashes["talk_base"] != hashes["talk_head"],
           json.dumps(hashes))

    nodes = {
        "chat_base": nodes_commit(BASE, "naroth/naroth_cli/chat.py"),
        "chat_parent": nodes_commit(PARENT, "naroth/naroth_cli/chat.py"),
        "chat_head": nodes_commit(HEAD, "naroth/naroth_cli/chat.py"),
        "repo_answers_base": nodes_commit(BASE, "naroth/naroth_cli/repo_answers.py"),
        "repo_answers_head": nodes_commit(HEAD, "naroth/naroth_cli/repo_answers.py"),
        "talk_base": nodes_commit(BASE, "naroth/naroth_cli/talk.py"),
        "talk_head": nodes_commit(HEAD, "naroth/naroth_cli/talk.py"),
        "limit": 16000,
    }
    payload["ast_nodes"] = nodes
    record("chat.py is 15,995 AST nodes (5 below 16,000; parent 16,000; base 15,988)",
           nodes["chat_base"] == 15988 and nodes["chat_parent"] == 16000
           and nodes["chat_head"] == 15995,
           json.dumps(nodes))
    record("repo_answers.py is unchanged at 25,430 AST nodes (over 16,000)",
           nodes["repo_answers_base"] == nodes["repo_answers_head"] == 25430,
           json.dumps(nodes))

    chat_diff = git(["diff", "--unified=0", BASE, HEAD,
                     "--", "naroth/naroth_cli/chat.py"])
    payload["chat_diff"] = chat_diff
    chat_added = [line for line in chat_diff.splitlines()
                  if line.startswith("+") and not line.startswith("+++")]
    chat_removed = [line for line in chat_diff.splitlines()
                    if line.startswith("-") and not line.startswith("---")]
    payload["chat_diff_added"] = chat_added
    payload["chat_diff_removed"] = chat_removed
    record("chat.py diff is only two reset flags and the /help set-literal change",
           chat_added == [
               "+        self._repo_topic_reset = True",
               "+        if name in {\"/help\", \"/\"}:",
               "+            self._repo_topic_reset = True",
           ] and chat_removed == [
               "-        if name == \"/help\" or name == \"/\":",
           ],
           json.dumps({"added": chat_added, "removed": chat_removed}))

    # Doc paragraph.
    doc = git(["show", f"{HEAD}:collaboration/laptop-coding-cli.md"])
    tokens = [
        "round 101 closed the stale pronoun-memory defect found on head `392c1e5`",
        "Every `/level` call and every `/repo` call now sets the topic reset flag on the command itself",
        "advances the topic epoch",
        "stale pending ambiguity choice",
        "6 of the 7 new round 100 tests fail on `1c64efd` and 1 of 7 passes",
        "test count: see the loader",
    ]
    paragraph = doc.rstrip().splitlines()[-1]
    payload["doc_tokens"] = {token: token in paragraph for token in tokens}
    old_doc = git(["show", f"{BASE}:collaboration/laptop-coding-cli.md"])
    payload["doc_606"] = {"old": old_doc.count("606"), "new": doc.count("606")}
    payload["doc_603"] = {"old": old_doc.count("603"), "new": doc.count("603")}
    record("Round 101 doc paragraph has claimed tokens and no hard-coded test count",
           all(payload["doc_tokens"].values())
           and payload["doc_606"] == {"old": 0, "new": 0}
           and payload["doc_603"]["old"] == payload["doc_603"]["new"],
           json.dumps({"tokens": payload["doc_tokens"],
                       "606": payload["doc_606"], "603": payload["doc_603"]}))

    passed = sum(1 for item in CHECKS if item["status"] == "PASS")
    failed = sum(1 for item in CHECKS if item["status"] == "FAIL")
    payload["summary"] = {"total": len(CHECKS), "pass": passed, "fail": failed}
    payload["checks"] = CHECKS
    (HERE / "round101_hygiene.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    for item in CHECKS:
        print(item["status"], item["name"], item["detail"][:300])
    print("SUMMARY", passed, "PASS", failed, "FAIL")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
