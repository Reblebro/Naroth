#!/usr/bin/env python3
"""Static hygiene and re-export checks for Round 102 on 72f54eb6.

Read-only against the two worktrees. Writes round102_hygiene.json.
"""
from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
WORKSPACE = Path("/workspace/chats/24405f955b5fb00969b70bc2")
HEAD = "72f54eb6a19657f41bd6862046f455714171566c"
PARENT = "a33dec3927a8c30896c397029fea4cc7c12b9838"
NEW_WT = Path("/tmp/naroth-cli-head-r102-24405f95")
OLD_WT = Path("/tmp/naroth-cli-old-r102-24405f95")
EXPECTED_GAP_SHA = "5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5"

EXPECTED_FILES = {
    "collaboration/laptop-coding-cli.md": "M",
    "naroth/naroth_cli/repo_answers.py": "M",
    "naroth/naroth_cli/repo_format.py": "A",
    "naroth/naroth_cli/repo_scan.py": "A",
    "naroth/tests/cli_phase2_round102_tests.py": "A",
    "naroth/tests/cli_phase2_round97_tests.py": "M",
    "naroth/tests/test_naroth_cli.py": "M",
}
TEST_METHODS = ["test_round102_project_structure_accepts_repo_answers_modules"]
CHECKS: list[dict] = []

NS_CODE = r'''
import inspect, json, re, textwrap, types
import naroth_cli.repo_answers as m

def src(v):
    try:
        return textwrap.dedent(inspect.getsource(v))
    except Exception as e:
        return f"<{type(e).__name__}>"

def canon(v):
    if isinstance(v, types.ModuleType):
        return ["module", v.__name__]
    if isinstance(v, type):
        return ["class", v.__qualname__, src(v)]
    if isinstance(v, types.FunctionType):
        return ["function", v.__qualname__, src(v)]
    if isinstance(v, re.Pattern):
        return ["pattern", v.pattern, v.flags]
    if isinstance(v, (frozenset, set)):
        return ["set", sorted([canon(x) for x in v], key=lambda z: json.dumps(z, sort_keys=True))]
    if isinstance(v, dict):
        return ["dict", sorted([[canon(k), canon(x)] for k, x in v.items()],
                               key=lambda z: json.dumps(z, sort_keys=True))]
    if isinstance(v, (list, tuple)):
        return [type(v).__name__, [canon(x) for x in v]]
    if isinstance(v, (str, int, float, bool, type(None))):
        return ["scalar", v]
    return ["other", type(v).__name__]

names = sorted(n for n in vars(m) if not (n.startswith("__") and n.endswith("__")))
items = {}
for n in names:
    v = getattr(m, n)
    items[n] = {"module": getattr(v, "__module__", None), "canon": canon(v)}
print(json.dumps({"doc": m.__doc__, "names": names, "items": items}, sort_keys=True))
'''


def record(name: str, ok: bool, detail: str = "", *, status: str | None = None) -> None:
    if status is None:
        status = "PASS" if ok else "FAIL"
    CHECKS.append({"name": name, "status": status, "detail": str(detail)[:4000]})
    print(f"{status} {name}: {str(detail)[:300]}")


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
    return git_text(["rev-parse", f"{commit}:{path}"])


def sha256_commit(commit: str, path: str) -> str:
    import hashlib
    data = git(["show", f"{commit}:{path}"], binary=True)
    return hashlib.sha256(data).hexdigest()


def nodes_commit(commit: str, path: str) -> int:
    data = git(["show", f"{commit}:{path}"], binary=True).decode("utf-8")
    return sum(1 for _ in ast.walk(ast.parse(data)))


def bytes_commit(commit: str, path: str) -> int:
    return len(git(["show", f"{commit}:{path}"], binary=True))


def run_ns_probe(target: Path) -> dict:
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(target / "naroth"),
    }
    proc = subprocess.run(
        [sys.executable, "-B", "-c", NS_CODE],
        cwd=str(target / "naroth"), env=env,
        capture_output=True, text=True, timeout=120, check=False,
    )
    if proc.returncode != 0:
        return {"error": proc.stderr[-2000:]}
    return json.loads(proc.stdout)


def top_defs(source: str) -> dict[str, str]:
    out = {}
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out[node.name] = ast.dump(node, include_attributes=False)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    value = node.value
                    out[target.id] = (ast.dump(value, include_attributes=False)
                                      if value is not None else "")
    return out


def import_from_sets(source: str, module_names: set[str]) -> dict[str, list[str]]:
    out = {name: [] for name in module_names}
    for node in ast.parse(source).body:
        if isinstance(node, ast.ImportFrom) and node.module in out:
            out[node.module].extend(alias.name for alias in node.names)
    return out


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
    record("Worktrees at exact heads 72f54eb6 and a33dec3 and clean",
           payload["worktree_heads"] == {"new": HEAD, "old": PARENT}
           and all(payload["worktree_clean"].values()),
           json.dumps({"heads": payload["worktree_heads"],
                       "clean": payload["worktree_clean"]}))

    chain = git(["rev-list", "--reverse", f"{PARENT}..{HEAD}"]).split()
    parent_of_head = git_text(["rev-parse", f"{HEAD}^"])
    payload["commit_chain"] = chain
    payload["parent_of_head"] = parent_of_head
    record("Head is a single commit on top of a33dec3",
           chain == [HEAD] and parent_of_head == PARENT,
           json.dumps({"chain": chain, "parent": parent_of_head}))

    changed = name_status(PARENT, HEAD)
    payload["changed_files"] = changed
    record("Only the 7 claimed files changed from a33dec3 to 72f54eb6",
           changed == EXPECTED_FILES, json.dumps(changed))

    # Node counts and bytes for changed, new, and untouched key files.
    node_files = [
        "naroth/naroth_cli/repo_answers.py",
        "naroth/naroth_cli/repo_scan.py",
        "naroth/naroth_cli/repo_format.py",
        "naroth/naroth_cli/chat.py",
        "naroth/naroth_cli/talk.py",
        "naroth/naroth_cli/native_planner.py",
        "naroth/naroth_cli/symbol_graph.py",
        "naroth/naroth_cli/gap_discovery.py",
        "naroth/naroth_cli/selfdev.py",
        "naroth/tests/cli_phase2_round102_tests.py",
        "naroth/tests/cli_phase2_round97_tests.py",
        "naroth/tests/test_naroth_cli.py",
    ]
    nodes: dict[str, dict] = {}
    for path in node_files:
        row = {"limit": 16000}
        for label, commit in (("old", PARENT), ("new", HEAD)):
            exists = subprocess.run(
                ["git", "-c", "safe.directory=*", "-C", str(WORKSPACE),
                 "cat-file", "-e", f"{commit}:{path}"],
                capture_output=True, check=False,
            ).returncode == 0
            if not exists:
                row[label] = None
                continue
            row[label] = {
                "nodes": nodes_commit(commit, path),
                "bytes": bytes_commit(commit, path),
                "blob": blob_hash(commit, path),
            }
        nodes[path] = row
    payload["nodes"] = nodes
    n = {path: row for path, row in nodes.items()}
    record("Claimed node counts match: repo_answers 14,132, repo_scan 5,886, repo_format 5,520, chat 15,995, round102 test 279",
           n["naroth/naroth_cli/repo_answers.py"]["old"]["nodes"] == 25430
           and n["naroth/naroth_cli/repo_answers.py"]["new"]["nodes"] == 14132
           and n["naroth/naroth_cli/repo_scan.py"]["old"] is None
           and n["naroth/naroth_cli/repo_scan.py"]["new"]["nodes"] == 5886
           and n["naroth/naroth_cli/repo_format.py"]["old"] is None
           and n["naroth/naroth_cli/repo_format.py"]["new"]["nodes"] == 5520
           and n["naroth/naroth_cli/chat.py"]["old"]["nodes"] == 15995
           and n["naroth/naroth_cli/chat.py"]["new"]["nodes"] == 15995
           and n["naroth/tests/cli_phase2_round102_tests.py"]["new"]["nodes"] == 279,
           json.dumps({k: v for k, v in n.items() if "repo_" in k or "round102" in k or "chat" in k}))
    record("All new split modules and chat.py are under the 16,000 node limit",
           all(n[p]["new"]["nodes"] <= 16000 for p in (
               "naroth/naroth_cli/repo_answers.py",
               "naroth/naroth_cli/repo_scan.py",
               "naroth/naroth_cli/repo_format.py",
               "naroth/naroth_cli/chat.py",
               "naroth/tests/cli_phase2_round102_tests.py",
           )),
           json.dumps({p: n[p]["new"]["nodes"] for p in (
               "naroth/naroth_cli/repo_answers.py",
               "naroth/naroth_cli/repo_scan.py",
               "naroth/naroth_cli/repo_format.py",
               "naroth/naroth_cli/chat.py",
               "naroth/tests/cli_phase2_round102_tests.py",
           )}))
    over_limit = [(p, row["new"]["nodes"]) for p, row in n.items()
                  if row["new"] and row["new"]["nodes"] > 16000]
    payload["over_limit_changed_or_key"] = over_limit
    expected_over = [
        ("naroth/naroth_cli/native_planner.py", 58067),
        ("naroth/naroth_cli/selfdev.py", 16749),
        ("naroth/tests/test_naroth_cli.py", 165543),
    ]
    unchanged_over = all(
        n[path]["old"]["nodes"] == n[path]["new"]["nodes"]
        for path, _nodes in expected_over
    )
    record("Over-16,000 files in the checked set are the same 3 unchanged files; all changed/new non-test source files are under the limit",
           over_limit == expected_over and unchanged_over,
           json.dumps({"over_limit": over_limit, "unchanged": unchanged_over}))

    unchanged = {}
    for path in (
        "naroth/naroth_cli/chat.py",
        "naroth/naroth_cli/talk.py",
        "naroth/naroth_cli/native_planner.py",
        "naroth/naroth_cli/symbol_graph.py",
        "naroth/naroth_cli/gap_discovery.py",
        "naroth/naroth_cli/selfdev.py",
    ):
        unchanged[path] = (n[path]["old"]["blob"] == n[path]["new"]["blob"]
                           and n[path]["old"]["nodes"] == n[path]["new"]["nodes"])
    payload["unchanged_key_files"] = unchanged
    record("chat.py, talk.py, native_planner.py, symbol_graph.py, gap_discovery.py, selfdev.py are byte-identical",
           all(unchanged.values()), json.dumps(unchanged))

    gap_sha = {
        "old": sha256_commit(PARENT, "naroth/naroth_cli/gap_discovery.py"),
        "new": sha256_commit(HEAD, "naroth/naroth_cli/gap_discovery.py"),
    }
    payload["gap_sha256"] = gap_sha
    record("gap_discovery.py SHA-256 matches expected on both heads",
           gap_sha["old"] == gap_sha["new"] == EXPECTED_GAP_SHA,
           json.dumps(gap_sha))

    # Definition / constant AST preservation and module split counts.
    base_source = git(["show", f"{PARENT}:naroth/naroth_cli/repo_answers.py"])
    split_sources = {
        name: git(["show", f"{HEAD}:naroth/naroth_cli/{name}"])
        for name in ("repo_answers.py", "repo_scan.py", "repo_format.py")
    }
    base_defs = top_defs(base_source)
    holders: dict[str, list[str]] = {name: [] for name in base_defs}
    for mod_name, source in split_sources.items():
        for name, digest in top_defs(source).items():
            if name in holders:
                holders[name].append(mod_name)
    missing_defs = [name for name, where in holders.items() if not where]
    holder_counts: dict[str, int] = {}
    for name, where in holders.items():
        if where:
            holder_counts[where[0]] = holder_counts.get(where[0], 0) + 1
    ast_diffs = []
    for name, digest in base_defs.items():
        ok = False
        for mod_name, source in split_sources.items():
            if name in top_defs(source) and top_defs(source)[name] == digest:
                ok = True
                break
        if not ok:
            ast_diffs.append(name)
    payload["definition_split"] = {
        "base_defs_and_consts": len(base_defs),
        "missing": missing_defs,
        "holders": holder_counts,
        "ast_diffs": ast_diffs,
    }
    record("All 130 base definitions and constants keep identical ASTs across the 3 modules (69/37/24)",
           len(base_defs) == 130 and not missing_defs and not ast_diffs
           and holder_counts == {"repo_answers.py": 69, "repo_scan.py": 37, "repo_format.py": 24},
           json.dumps(payload["definition_split"]))

    imports = import_from_sets(split_sources["repo_answers.py"],
                               {"repo_scan", "repo_format"})
    scan_defined = set(top_defs(split_sources["repo_scan.py"]))
    format_defined = set(top_defs(split_sources["repo_format.py"]))
    payload["reexport_imports"] = {
        "repo_scan": len(imports["repo_scan"]),
        "repo_format": len(imports["repo_format"]),
        "scan_defined": len(scan_defined),
        "format_defined": len(format_defined),
    }
    record("repo_answers imports 37 names from repo_scan and 24 from repo_format (explicit, no star)",
           len(imports["repo_scan"]) == 37 and len(imports["repo_format"]) == 24
           and set(imports["repo_scan"]) == scan_defined
           and set(imports["repo_format"]) == format_defined
           and len(set(imports["repo_scan"])) == 37
           and len(set(imports["repo_format"])) == 24,
           json.dumps(payload["reexport_imports"]))

    # Runtime namespace comparison.
    old_ns = run_ns_probe(OLD_WT)
    new_ns = run_ns_probe(NEW_WT)
    if "error" in old_ns or "error" in new_ns:
        record("Runtime namespace probe runs on both heads", False,
               json.dumps({"old": old_ns.get("error"), "new": new_ns.get("error")}))
        payload["ns"] = {"old": old_ns, "new": new_ns}
    else:
        old_names = set(old_ns["names"])
        new_names = set(new_ns["names"])
        missing_all = sorted(old_names - new_names)
        extra_all = sorted(new_names - old_names)
        missing_public = [name for name in missing_all if not name.startswith("_")]
        old_public = {name for name in old_names if not name.startswith("_")}
        new_public = {name for name in new_names if not name.startswith("_")}
        canon_diffs = [name for name in sorted(old_names & new_names)
                       if old_ns["items"][name]["canon"] != new_ns["items"][name]["canon"]]
        moved_module = {}
        for name in sorted(old_names & new_names):
            oi = old_ns["items"][name]
            ni = new_ns["items"][name]
            if oi["module"] == "naroth_cli.repo_answers" and ni["module"] in (
                    "naroth_cli.repo_scan", "naroth_cli.repo_format"):
                moved_module[name] = ni["module"]
        moved_counts = {}
        for mod in moved_module.values():
            moved_counts[mod] = moved_counts.get(mod, 0) + 1
        payload["ns"] = {
            "old_count": len(old_names),
            "new_count": len(new_names),
            "missing_all": missing_all,
            "extra_all": extra_all,
            "missing_public": missing_public,
            "public_equal": old_public == new_public,
            "public_count": len(old_public),
            "canon_diffs": canon_diffs,
            "moved_function_class_counts": moved_counts,
            "old_doc": old_ns.get("doc"),
            "new_doc": new_ns.get("doc"),
        }
        record("Every public name from a33dec3 is still on repo_answers with the same value/source",
               not missing_public and old_public == new_public and not extra_all and not canon_diffs,
               json.dumps(payload["ns"]))
        record("Only the 3 private loop variables (_lang_ext/_lang_key/_lang_value) are absent from repo_answers; none is referenced",
               missing_all == ["_lang_ext", "_lang_key", "_lang_value"],
               json.dumps({"missing_all": missing_all, "counts": moved_counts}))

        # Re-export identity in a fresh head process.
        ident_code = (
            "import json\n"
            "import naroth_cli.repo_answers as ra\n"
            "import naroth_cli.repo_scan as scan\n"
            "import naroth_cli.repo_format as fmt\n"
            "from ast import literal_eval\n"
            "import sys\n"
            "scan_names = literal_eval(sys.argv[1])\n"
            "fmt_names = literal_eval(sys.argv[2])\n"
            "bad = [n for n in scan_names if getattr(ra, n, None) is not getattr(scan, n)]\n"
            "bad += [n for n in fmt_names if getattr(ra, n, None) is not getattr(fmt, n)]\n"
            "print(json.dumps({'bad': bad, 'checked': len(scan_names)+len(fmt_names)}))\n"
        )
        proc = subprocess.run(
            [sys.executable, "-B", "-c", ident_code,
             repr(sorted(imports["repo_scan"])), repr(sorted(imports["repo_format"]))],
            cwd=str(NEW_WT / "naroth"),
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
                 "PYTHONPATH": str(NEW_WT / "naroth")},
            capture_output=True, text=True, timeout=120, check=False,
        )
        ident = json.loads(proc.stdout) if proc.returncode == 0 else {"error": proc.stderr[-1000:]}
        payload["reexport_identity"] = ident
        record("All 61 re-exported names are the same objects as in repo_scan/repo_format",
               ident.get("bad") == [] and ident.get("checked") == 61,
               json.dumps(ident))

        # Referenced repo_answers names across all .py files via AST.
        refs: dict[str, list[str]] = {}
        from_imports: dict[str, list[str]] = {}
        for path in sorted(NEW_WT.rglob("*.py")):
            if ".git" in path.parts or "__pycache__" in path.parts:
                continue
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (SyntaxError, UnicodeDecodeError):
                continue
            rel = path.relative_to(NEW_WT).as_posix()
            for node in ast.walk(tree):
                if (isinstance(node, ast.Attribute)
                        and isinstance(node.value, ast.Name)
                        and node.value.id == "repo_answers"):
                    refs.setdefault(node.attr, []).append(rel)
                elif (isinstance(node, ast.ImportFrom)
                      and node.module == "naroth_cli.repo_answers"):
                    for alias in node.names:
                        from_imports.setdefault(alias.name, []).append(rel)
        referenced = set(refs) | set(from_imports)
        missing_refs = sorted(name for name in referenced if name not in new_names)
        missing_refs_old = sorted(name for name in referenced if name not in old_names)
        payload["referenced_names"] = {
            "attributes": {name: sorted(set(files)) for name, files in refs.items()},
            "from_imports": from_imports,
            "missing_on_new": missing_refs,
            "missing_on_old": missing_refs_old,
        }
        record("Every repo_answers name referenced by repo code/tests exists on head and existed on a33dec3",
               not missing_refs and not missing_refs_old,
               json.dumps(payload["referenced_names"]))

        # Flat (non-package) import behavior.
        def flat_import(target: Path) -> dict:
            proc = subprocess.run(
                [sys.executable, "-B", "-c",
                 "import repo_answers; print('ok', len(vars(repo_answers)))"],
                cwd=str(target / "naroth" / "naroth_cli"),
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                capture_output=True, text=True, timeout=60, check=False,
            )
            return {"returncode": proc.returncode,
                    "stdout": proc.stdout.strip(),
                    "stderr_tail": proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else ""}
        flat_old = flat_import(OLD_WT)
        flat_new = flat_import(NEW_WT)
        payload["flat_import"] = {"old": flat_old, "new": flat_new}
        record("Package import works; flat top-level import repo_answers (no package) changed",
               flat_new["returncode"] != 0,
               f"old={flat_old} new={flat_new}", status="LIMIT")

    # Round 102 test file shape and mixin chain.
    test_text = git(["show", f"{HEAD}:naroth/tests/cli_phase2_round102_tests.py"])
    methods = re.findall(r"^\s+def (test_[A-Za-z0-9_]+)\(", test_text, re.M)
    payload["round102_test_methods"] = methods
    record("Round 102 test file has exactly the 1 claimed test",
           methods == TEST_METHODS, json.dumps(methods))
    skip_hits = re.findall(
        r"\b(?:skipTest|skipIf|skipUnless|expectedFailure|unittest\.skip)\b", test_text)
    payload["skip_hits"] = skip_hits
    record("Round 102 test file has no skips", not skip_hits, json.dumps(skip_hits))
    imports_lines = [line.strip() for line in test_text.splitlines()
                     if line.startswith("import ") or line.startswith("from ")
                     or line.strip().startswith("import ")]
    payload["round102_imports"] = imports_lines
    allowed = ("from __future__", "import ast", "import shutil", "import project_structure",
               "from tests.")
    record("Round 102 test imports are stdlib/local only",
           all(any(line.startswith(prefix) for prefix in allowed) for line in imports_lines),
           json.dumps(imports_lines))

    r97 = git(["show", f"{HEAD}:naroth/tests/cli_phase2_round97_tests.py"])
    r102 = test_text
    cls_lines = {
        "round102": re.findall(r"^class R102Mixin\(([^)]*)\):", r102, re.M),
        "round97": re.findall(r"^class R97Mixin\(([^)]*)\):", r97, re.M),
        "r97_import": re.findall(
            r"^from tests\.cli_phase2_round102_tests import (\S+)", r97, re.M),
    }
    payload["mixin_chain"] = cls_lines
    record("R102Mixin extends R101 and round 97 extends R102",
           cls_lines["round102"] == ["R101Mixin"]
           and cls_lines["round97"] == ["R102Mixin"]
           and cls_lines["r97_import"] == ["R102Mixin"],
           json.dumps(cls_lines))

    r97_diff = git(["diff", "--unified=0", PARENT, HEAD,
                    "--", "naroth/tests/cli_phase2_round97_tests.py"])
    r97_changed = [line for line in r97_diff.splitlines()
                   if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))]
    payload["round97_diff"] = r97_changed
    record("Round 97 test diff only points at R101Mixin -> R102Mixin",
           len(r97_changed) == 4
           and all("R101Mixin" in line or "R102Mixin" in line for line in r97_changed),
           json.dumps(r97_changed))

    tnc_diff = git(["diff", "--unified=0", PARENT, HEAD,
                    "--", "naroth/tests/test_naroth_cli.py"])
    tnc_changed = [line for line in tnc_diff.splitlines()
                   if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))]
    payload["test_naroth_cli_diff"] = tnc_changed
    record("test_naroth_cli.py diff only updates EXPECTED_CLI_TEST_COUNT 606 -> 607",
           tnc_changed == ["-EXPECTED_CLI_TEST_COUNT = 606",
                           "+EXPECTED_CLI_TEST_COUNT = 607"],
           json.dumps(tnc_changed))
    tnc_bytes = bytes_commit(HEAD, "naroth/tests/test_naroth_cli.py")
    payload["test_naroth_cli_bytes"] = {
        "old": bytes_commit(PARENT, "naroth/tests/test_naroth_cli.py"),
        "new": tnc_bytes,
    }
    record("test_naroth_cli.py stays the same byte size (1,048,556, 20 below 1 MiB)",
           payload["test_naroth_cli_bytes"] == {"old": 1048556, "new": 1048556},
           json.dumps(payload["test_naroth_cli_bytes"]))

    test_files = [line for line in git(["ls-tree", "-r", "--name-only", HEAD,
                                        "naroth/tests"]).splitlines()
                  if line.endswith(".py")]
    changed_tests = {"naroth/tests/cli_phase2_round102_tests.py",
                     "naroth/tests/cli_phase2_round97_tests.py",
                     "naroth/tests/test_naroth_cli.py"}
    differing = []
    for rel in test_files:
        if rel in changed_tests:
            continue
        if blob_hash(PARENT, rel) != blob_hash(HEAD, rel):
            differing.append(rel)
    payload["other_test_files"] = {
        "checked": len(test_files) - len(changed_tests),
        "differing": differing,
    }
    record("All other test files are byte-identical from a33dec3",
           not differing, json.dumps(payload["other_test_files"]))

    # Doc paragraph.
    doc = git(["show", f"{HEAD}:collaboration/laptop-coding-cli.md"])
    old_doc = git(["show", f"{PARENT}:collaboration/laptop-coding-cli.md"])
    paragraph = doc.rstrip().splitlines()[-1]
    tokens = [
        "round 102 split `repo_answers.py`",
        "`repo_scan.py` for file and scope scanning",
        "`repo_format.py` for answer formatting",
        "Every public and private name that callers and tests use is still importable from `repo_answers.py` through re-exports",
        "behavior is unchanged",
        "Router, planner, `/level`, and `chat.py` are untouched",
        "It fails on `a33dec3` and passes on the new head",
        "(test count: see the loader)",
    ]
    token_hits = {token: token in paragraph for token in tokens}
    payload["doc"] = {
        "tokens": token_hits,
        "count_607": {"old": old_doc.count("607"), "new": doc.count("607")},
        "count_606": {"old": old_doc.count("606"), "new": doc.count("606")},
    }
    record("Round 102 doc paragraph has the claimed tokens and no hard-coded new test count",
           all(token_hits.values())
           and payload["doc"]["count_607"] == {"old": 0, "new": 0}
           and payload["doc"]["count_606"]["old"] == payload["doc"]["count_606"]["new"],
           json.dumps(payload["doc"]))

    payload["worktree_clean_after"] = {
        "new": git_text(["status", "--porcelain"], NEW_WT) == "",
        "old": git_text(["status", "--porcelain"], OLD_WT) == "",
    }
    record("Worktrees still clean after static checks",
           all(payload["worktree_clean_after"].values()),
           json.dumps(payload["worktree_clean_after"]))

    passed = sum(1 for item in CHECKS if item["status"] == "PASS")
    failed = sum(1 for item in CHECKS if item["status"] == "FAIL")
    limits = sum(1 for item in CHECKS if item["status"] == "LIMIT")
    payload["summary"] = {"total": len(CHECKS), "pass": passed, "fail": failed,
                          "limit": limits}
    payload["checks"] = CHECKS
    (HERE / "round102_hygiene.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("SUMMARY", passed, "PASS", failed, "FAIL", limits, "LIMIT")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
