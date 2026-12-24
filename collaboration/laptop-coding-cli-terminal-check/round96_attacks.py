#!/usr/bin/env python3
"""Round 96 attacks, real-run wiring checks, prune edges and honesty checks.

Uses the R96 checkout at /tmp/naroth-cli-head-r96-24405f95, the R95 parent at
/tmp/naroth-cli-head-r95-24405f95, and small temp fixtures. Does not change
product code. Writes round96_attacks.json.
"""
from __future__ import annotations

import ast
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from unittest import mock

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
EXPECTED_HEAD = "5a0784cd844321ac2d0064843155ae84214dd4dc"
PARENT_HEAD = "7038ea86b7dbe0a2b9b079972e92f4e86dcacd96"
TARGET = Path("/tmp/naroth-cli-head-r96-24405f95")
OLD_TARGET = Path("/tmp/naroth-cli-head-r95-24405f95")
GAP_SHA256 = "5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5"

ALLOWED_STDLIB = set(sys.stdlib_module_names)


def git(args: list[str], cwd: Path = TARGET) -> str:
    proc = subprocess.run(
        ["git", "-c", f"safe.directory={cwd}", "-C", str(cwd), *args],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {args} failed: {proc.stderr.strip()}")
    return proc.stdout


def function_dumps(tree) -> dict[str, str]:
    out: dict[str, str] = {}

    def visit(node, classes):
        if isinstance(node, ast.ClassDef):
            for child in node.body:
                visit(child, classes + [node.name])
            return
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            key = ".".join(classes + [node.name])
            out[key] = ast.dump(node, include_attributes=False)
        for child in ast.iter_child_nodes(node):
            visit(child, classes)

    visit(tree, [])
    return out


def make_base(root: Path, name: str, tests: dict[str, str],
              modules: dict[str, str]) -> Path:
    base = root / name / "naroth"
    (base / "naroth_cli").mkdir(parents=True)
    (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
    for rel, text in modules.items():
        path = base / "naroth_cli" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    (base / "tests").mkdir()
    (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
    for rel, text in tests.items():
        path = base / "tests" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return base


def inspect_loader(naroth_dir: Path, home: Path) -> dict:
    code = (
        "import json, sys, unittest\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import tests.test_naroth_cli as main_mod\n"
        "mods = {}\n"
        "for name in ('cli_phase2_round92_tests', 'cli_phase2_round93_tests',\n"
        "             'cli_phase2_round94_tests', 'cli_phase2_round95_tests',\n"
        "             'cli_phase2_round96_tests'):\n"
        "    try:\n"
        "        mods[name] = __import__('tests.' + name, fromlist=['*'])\n"
        "    except Exception:\n"
        "        mods[name] = None\n"
        "suite = unittest.TestLoader().loadTestsFromName('tests.test_naroth_cli')\n"
        "def walk(s):\n"
        "    for t in s:\n"
        "        if isinstance(t, unittest.TestSuite):\n"
        "            yield from walk(t)\n"
        "        else:\n"
        "            yield t.id()\n"
        "ids = sorted(walk(suite))\n"
        "r92 = mods['cli_phase2_round92_tests']\n"
        "r93 = mods['cli_phase2_round93_tests']\n"
        "r94 = mods['cli_phase2_round94_tests']\n"
        "r95 = mods['cli_phase2_round95_tests']\n"
        "r96 = mods['cli_phase2_round96_tests']\n"
        "def bases(obj):\n"
        "    return [b.__name__ for b in obj.__bases__] if obj else None\n"
        "print(json.dumps({\n"
        "  'count': suite.countTestCases(),\n"
        "  'ids': ids,\n"
        "  'expected_count': getattr(main_mod, 'EXPECTED_CLI_TEST_COUNT', None),\n"
        "  'mro': [c.__name__ for c in main_mod.NarothCliTests.__mro__],\n"
        "  'r92_bases': bases(getattr(r92, 'R92Mixin', None)),\n"
        "  'r93_bases': bases(getattr(r93, 'R93Mixin', None)),\n"
        "  'r94_bases': bases(getattr(r94, 'R94Mixin', None)),\n"
        "  'r95_bases': bases(getattr(r95, 'R95Mixin', None)),\n"
        "  'r96_bases': bases(getattr(r96, 'R96Mixin', None)),\n"
        "  'r92_tests': sorted(n for n in vars(r92.R92Mixin) if n.startswith('test_')) if r92 else None,\n"
        "  'r93_tests': sorted(n for n in vars(r93.R93Mixin) if n.startswith('test_')) if r93 else None,\n"
        "  'r94_tests': sorted(n for n in vars(r94.R94Mixin) if n.startswith('test_')) if r94 else None,\n"
        "  'r95_tests': sorted(n for n in vars(r95.R95Mixin) if n.startswith('test_')) if r95 else None,\n"
        "  'r96_tests': sorted(n for n in vars(r96.R96Mixin) if n.startswith('test_')) if r96 else None,\n"
        "}))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-B", "-c", code, str(naroth_dir)],
        cwd=str(naroth_dir), capture_output=True, text=True, timeout=300,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "HOME": str(home)},
        check=False,
    )
    if proc.returncode != 0:
        return {"count": None, "ids": [], "error": proc.stderr.strip()[-1200:]}
    data = json.loads(proc.stdout)
    data["error"] = ""
    return data


def main() -> int:
    head = git(["rev-parse", "HEAD"]).strip()
    parent = git(["rev-parse", "HEAD^"]).strip()
    sys.path.insert(0, str(TARGET / "naroth"))
    import naroth_cli  # noqa: E402,F401
    from naroth_cli import (  # noqa: E402
        core, gap_discovery, native_planner, repo as repo_mod, runner, selfdev,
        skills, symbol_graph, theme,
    )
    from tests.cli_memory_fixtures import MISSING_IMAGE  # noqa: E402

    checks: list[dict] = []
    detail: dict = {}

    def add(check_id, requirement, passed, detail_text, outcome=None):
        if outcome is None:
            outcome = "PASS" if passed else "FAIL"
        checks.append({
            "id": check_id, "requirement": requirement,
            "passed": bool(passed), "outcome": outcome,
            "detail": detail_text,
        })
        print(f"{outcome} {check_id}", flush=True)

    def cache_entries() -> list[tuple]:
        return list(symbol_graph._SCAN_CACHE)

    real_parse = ast.parse
    parse_calls: list[str] = []

    def counting_parse(source, filename="<unknown>", mode="exec", *args, **kwargs):
        parse_calls.append(str(filename))
        return real_parse(source, filename=filename, mode=mode, *args, **kwargs)

    def counting_build(base: Path):
        parse_calls.clear()
        started = time.perf_counter()
        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            graph = symbol_graph.build(base)
        elapsed = time.perf_counter() - started
        calls = list(parse_calls)
        parse_calls.clear()
        return graph, calls, elapsed

    def expected_graph(base: Path):
        fpairs = sorted({
            (str(m).strip(), str(f).strip())
            for m, f in gap_discovery.called_functions(base)
        })
        pair_set = set(fpairs)
        edges = sorted({
            (str(site.get("module")).strip(), str(site.get("name")).strip(),
             str(site.get("test_id")).strip())
            for site in gap_discovery.test_call_sites(base)
            if isinstance(site, dict)
            and (str(site.get("module")).strip(), str(site.get("name")).strip()) in pair_set
        })
        return fpairs, edges

    def make_repo_fixture(root: Path, name: str, calc: str, test: str) -> Path:
        repo = root / name
        repo.mkdir(parents=True)
        (repo / "calc.py").write_text(calc, encoding="utf-8")
        (repo / "test_calc.py").write_text(test, encoding="utf-8")
        (repo / ".naroth.json").write_text(
            json.dumps({"test": ["python3", "-m", "unittest", "-q"],
                        "docker_image": "missing:0"}, indent=2) + "\n",
            encoding="utf-8",
        )
        repo_mod.git(repo, "init")
        repo_mod.git(repo, "add", ".")
        repo_mod.git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                     "commit", "-m", "initial fixture")
        return repo

    def make_theme_copy(root: Path, name: str) -> Path:
        copy = root / name
        base = copy / "naroth"
        (base / "naroth_cli").mkdir(parents=True)
        shutil.copytree(
            TARGET / "naroth" / "naroth_cli", base / "naroth_cli",
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        (base / "tests").mkdir()
        (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (base / "tests" / "test_naroth_cli.py").write_text(
            "import unittest\n\nclass T(unittest.TestCase):\n"
            "    def test_small(self):\n        self.assertTrue(True)\n",
            encoding="utf-8",
        )
        (base / "tests" / "test_theme_fg.py").write_text(
            "import unittest\n"
            "from naroth_cli import theme\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_fg(self):\n"
            "        self.assertEqual(theme._fg((1, 2, 3)), \"\\x1b[38;2;1;2;3m\")\n"
            "        self.assertEqual(theme._fg((1, 2, 3), True), \"\\x1b[1m\\x1b[38;2;1;2;3m\")\n",
            encoding="utf-8",
        )
        edits = selfdev._clip_gap_edits(base, copy)
        if not edits:
            raise RuntimeError("no clip gap edits")
        repo_path = base / "naroth_cli" / "repo.py"
        repo_path.write_text(
            repo_path.read_text(encoding="utf-8").replace(edits[0]["old"], edits[0]["new"], 1),
            encoding="utf-8",
        )
        theme_path = base / "naroth_cli" / "theme.py"
        theme_text = theme_path.read_text(encoding="utf-8")
        old_fg = (
            "def _fg(rgb, bright=False):\n"
            "    prefix = \"\\x1b[1m\" if bright else \"\"\n"
            "    return prefix + f\"\\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m\"\n"
        )
        if old_fg not in theme_text:
            raise RuntimeError("theme fixture text missing")
        theme_path.write_text(
            theme_text.replace(
                old_fg, old_fg.replace("return prefix + f", "return prefix - f"), 1,
            ),
            encoding="utf-8",
        )
        config = {
            "test": [
                "env", "PYTHONPATH=naroth", "python3", "-B", "-m", "unittest",
                "discover", "-s", "naroth/tests", "-p", "test_theme_fg.py", "-q",
            ],
            "docker_image": MISSING_IMAGE,
        }
        (copy / ".naroth.json").write_text(json.dumps(config) + "\n", encoding="utf-8")
        repo_mod.git(copy, "init")
        repo_mod.git(copy, "add", ".")
        repo_mod.git(copy, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                     "commit", "-m", "round 95 self-development copy")
        return copy

    def make_full_copy(root: Path, name: str, add_round95_test: bool = True) -> Path:
        copy = root / name
        base = copy / "naroth"
        shutil.copytree(
            TARGET / "naroth", base,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        if add_round95_test:
            (base / "tests" / "test_round95_theme_fg.py").write_text(
                "import unittest\n"
                "from naroth_cli import theme\n\n"
                "class Round95ThemeTests(unittest.TestCase):\n"
                "    def test_fg_combines_prefix(self):\n"
                "        self.assertEqual(theme._fg((236, 188, 72)), '\\x1b[38;2;236;188;72m')\n"
                "        self.assertEqual(theme._fg((58, 16, 92), True), '\\x1b[1m\\x1b[38;2;58;16;92m')\n",
                encoding="utf-8",
            )
        edits = selfdev._clip_gap_edits(base, copy)
        if not edits:
            raise RuntimeError("no full clip gap edits")
        repo_path = base / "naroth_cli" / "repo.py"
        repo_path.write_text(
            repo_path.read_text(encoding="utf-8").replace(edits[0]["old"], edits[0]["new"], 1),
            encoding="utf-8",
        )
        theme_path = base / "naroth_cli" / "theme.py"
        theme_text = theme_path.read_text(encoding="utf-8")
        old_fg = (
            "def _fg(rgb, bright=False):\n"
            "    prefix = \"\\x1b[1m\" if bright else \"\"\n"
            "    return prefix + f\"\\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m\"\n"
        )
        if old_fg not in theme_text:
            raise RuntimeError("full theme fixture text missing")
        theme_path.write_text(
            theme_text.replace(
                old_fg, old_fg.replace("return prefix + f", "return prefix - f"), 1,
            ),
            encoding="utf-8",
        )
        config = {
            "test": [
                "env", "PYTHONPATH=naroth", "python3", "-B", "-m", "unittest",
                "discover", "-s", "naroth/tests", "-p", "test_round95_theme_fg.py", "-q",
            ],
            "docker_image": MISSING_IMAGE,
        }
        (copy / ".naroth.json").write_text(json.dumps(config) + "\n", encoding="utf-8")
        repo_mod.git(copy, "init")
        repo_mod.git(copy, "add", ".")
        repo_mod.git(copy, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                     "commit", "-m", "round 95 full clean-repo copy")
        return copy

    with tempfile.TemporaryDirectory(prefix="naroth-r96-attacks-") as temp_name:
        root = Path(temp_name)
        home = root / "home"
        home.mkdir()
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            # ================= HYGIENE =================
            status = git(["status", "--porcelain"]).strip()
            commit_info = git(["log", "-1", "--format=%H|%P|%s"]).strip()
            changed = sorted(
                line for line in git([
                    "diff", "--name-status", f"{PARENT_HEAD}..{head}",
                ]).strip().splitlines() if line
            )
            gap_bytes = (TARGET / "naroth" / "naroth_cli" / "gap_discovery.py").read_bytes()
            gap_sha = hashlib.sha256(gap_bytes).hexdigest()
            add("H1-COMMIT-AND-DIFF",
                "Target worktree is clean at 5a0784cd with parent 7038ea86; changed files match the 6 files; gap_discovery.py SHA-256 matches",
                status == "" and head == EXPECTED_HEAD and parent == PARENT_HEAD
                and len(changed) == 6 and gap_sha == GAP_SHA256,
                f"status={status!r}; commit={commit_info}; changed={changed}; gap_sha256={gap_sha}.")
            detail["H1"] = {"status": status, "commit": commit_info,
                            "changed": changed, "gap_sha256": gap_sha}

            # ================= CLAIM 1: B4 CACHE PRUNE =================
            alpha_src = "def one():\n    return 1\n"
            simple_test = (
                "import unittest\nfrom naroth_cli import alpha\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_one(self):\n"
                "        self.assertEqual(alpha.one(), 1)\n"
            )

            # B4 delete: 2 files + sibling tree entry -> delete both base files -> 0 base entries.
            base_del = make_base(root, "b4-delete", {"test_a.py": simple_test, "test_b.py": simple_test},
                                 {"alpha.py": alpha_src})
            other_del = make_base(root, "b4-delete-other", {"test_other.py": simple_test},
                                  {"alpha.py": alpha_src})
            symbol_graph._SCAN_CACHE.clear()
            g_del_cold, del_cold_calls, _ = counting_build(base_del)
            g_other, other_calls, _ = counting_build(other_del)
            keys_after_cold = sorted(Path(k[0]).name for k in cache_entries())
            (base_del / "tests" / "test_a.py").unlink()
            (base_del / "tests" / "test_b.py").unlink()
            g_del_after, del_after_calls, _ = counting_build(base_del)
            keys_after_del = sorted(Path(k[0]).name for k in cache_entries())
            g_del_warm, del_warm_calls, _ = counting_build(base_del)
            b4_del_ok = (
                g_del_cold.pairs == [("alpha", "one")]
                and len(del_cold_calls) == 2 and len(other_calls) == 1
                and keys_after_cold == ["test_a.py", "test_b.py", "test_other.py"]
                and g_del_after.pairs == [] and g_del_after.edges() == []
                and del_after_calls == []
                and keys_after_del == ["test_other.py"]
                and g_del_warm.pairs == [] and del_warm_calls == []
            )
            add("B4-DELETE-EMPTIES-CACHE",
                "After deleting both test files, 2 stale entries go to 0; the sibling tree entry stays; warm build parses 0",
                b4_del_ok,
                f"cold cache names={keys_after_cold}; cold calls={del_cold_calls}/{other_calls}; "
                f"after delete cache names={keys_after_del} (expected only test_other.py); "
                f"pairs after delete={g_del_after.pairs}; edges={g_del_after.edges()}; "
                f"delete build parse calls={del_after_calls}; warm parse calls={del_warm_calls}.")
            detail["B4_DELETE"] = {"cold_names": keys_after_cold, "after_delete_names": keys_after_del,
                                    "after_delete_pairs": g_del_after.pairs,
                                    "after_delete_calls": del_after_calls,
                                    "warm_calls": del_warm_calls}

            # B4 20 renames with one live file.
            base_ren = make_base(root, "b4-renames", {"test_r000.py": simple_test},
                                 {"alpha.py": alpha_src})
            symbol_graph._SCAN_CACHE.clear()
            g_ren_cold, ren_cold_calls, _ = counting_build(base_ren)
            current = "test_r000.py"
            ren_entries = []
            ren_caller_ok = True
            for number in range(1, 21):
                nxt = f"test_r{number:03d}.py"
                (base_ren / "tests" / current).rename(base_ren / "tests" / nxt)
                current = nxt
                g_ren, calls, _ = counting_build(base_ren)
                ren_entries.append(len(cache_entries()))
                if g_ren.who_calls("alpha", "one") != [f"tests.{Path(current).stem}.T.test_one"]:
                    ren_caller_ok = False
                if calls != [Path(current).name]:
                    ren_caller_ok = False
            g_ren_warm, ren_warm_calls, _ = counting_build(base_ren)
            final_keys = sorted(Path(k[0]).name for k in cache_entries())
            b4_ren_ok = (
                ren_cold_calls == ["test_r000.py"]
                and ren_entries == [1] * 20
                and final_keys == ["test_r020.py"]
                and ren_warm_calls == [] and ren_caller_ok
                and g_ren_warm.who_calls("alpha", "one") == ["tests.test_r020.T.test_one"]
            )
            add("B4-TWENTY-RENAMES-KEEP-ONE",
                "20 renames with one live test file keep one cache entry at every step and a warm build parses 0",
                b4_ren_ok,
                f"entries after each of 20 renames={ren_entries}; final cache names={final_keys}; "
                f"warm parse calls={ren_warm_calls}; caller/parse correctness each cycle={ren_caller_ok}.")
            detail["B4_RENAMES"] = {"entries": ren_entries, "final_names": final_keys,
                                     "warm_calls": ren_warm_calls}

            # Optional old-head comparison on the same 20-rename fixture.
            old_number = None
            old_fixture = make_base(root, "b4-old-renames", {"test_r000.py": simple_test},
                                    {"alpha.py": alpha_src})
            old_code = (
                "import json, sys\n"
                "sys.path.insert(0, sys.argv[1])\n"
                "from naroth_cli import symbol_graph\n"
                "from pathlib import Path\n"
                "base = Path(sys.argv[2])\n"
                "symbol_graph._SCAN_CACHE.clear()\n"
                "symbol_graph.build(base)\n"
                "cur = 'test_r000.py'\n"
                "for i in range(1, 21):\n"
                "    nxt = f'test_r{i:03d}.py'\n"
                "    (base / 'tests' / cur).rename(base / 'tests' / nxt)\n"
                "    cur = nxt\n"
                "    symbol_graph.build(base)\n"
                "print(len(symbol_graph._SCAN_CACHE))\n"
            )
            proc_old = subprocess.run(
                [sys.executable, "-B", "-c", old_code,
                 str(OLD_TARGET / "naroth"), str(old_fixture)],
                capture_output=True, text=True, timeout=60, check=False,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )
            if proc_old.returncode == 0 and proc_old.stdout.strip().isdigit():
                old_number = int(proc_old.stdout.strip())
            detail["B4_OLD_HEAD_20_RENAMES"] = old_number

            # 300-file warm build and live count.
            base_300 = make_base(root, "b4-300", {}, {"alpha.py": alpha_src})
            for number in range(300):
                path = base_300 / "tests" / f"test_m{number:04d}.py"
                path.write_text(simple_test, encoding="utf-8")
            symbol_graph._SCAN_CACHE.clear()
            g300_cold, calls300_cold, t300_cold = counting_build(base_300)
            k300_cold = len(cache_entries())
            g300_warm, calls300_warm, t300_warm = counting_build(base_300)
            k300_warm = len(cache_entries())
            (base_300 / "tests" / "test_m0000.py").unlink()
            g300_del, calls300_del, t300_del = counting_build(base_300)
            k300_del = len(cache_entries())
            g300_after, calls300_after, _ = counting_build(base_300)
            b4_300_ok = (
                len(calls300_cold) == 300 and k300_cold == 300
                and calls300_warm == [] and k300_warm == 300
                and len(g300_warm.edges()) == 300
                and calls300_del == [] and k300_del == 299
                and calls300_after == [] and len(g300_after.edges()) == 299
            )
            add("B4-WARM-300-FILES-LIVE-COUNT",
                "300 test files: cold parses 300, warm parses 0, cache equals 300 live files; deleting one leaves 299 and parses 0",
                b4_300_ok,
                f"300 cold calls={len(calls300_cold)} cache={k300_cold} time={t300_cold:.3f}s; "
                f"warm calls={calls300_warm} cache={k300_warm} time={t300_warm:.3f}s edges={len(g300_warm.edges())}; "
                f"after delete one build calls={calls300_del} cache={k300_del} time={t300_del:.3f}s; "
                f"next warm calls={calls300_after} edges={len(g300_after.edges())}.")
            detail["B4_300"] = {"cold_calls": len(calls300_cold), "cold_seconds": t300_cold,
                                 "warm_calls": len(calls300_warm), "warm_seconds": t300_warm,
                                 "cache": k300_cold, "after_delete_cache": k300_del,
                                 "after_delete_calls": calls300_del}

            # 2000-file warm build and live count.
            base_2000 = make_base(root, "b4-2000", {}, {"alpha.py": alpha_src})
            for number in range(2000):
                (base_2000 / "tests" / f"test_m{number:04d}.py").write_text(
                    simple_test, encoding="utf-8",
                )
            symbol_graph._SCAN_CACHE.clear()
            g2000_cold, calls2000_cold, t2000_cold = counting_build(base_2000)
            k2000_cold = len(cache_entries())
            g2000_warm, calls2000_warm, t2000_warm = counting_build(base_2000)
            k2000_warm = len(cache_entries())
            (base_2000 / "tests" / "test_m0000.py").unlink()
            g2000_del, calls2000_del, t2000_del = counting_build(base_2000)
            k2000_del = len(cache_entries())
            g2000_after, calls2000_after, _ = counting_build(base_2000)
            b4_2000_ok = (
                len(calls2000_cold) == 2000 and k2000_cold == 2000
                and calls2000_warm == [] and k2000_warm == 2000
                and len(g2000_warm.edges()) == 2000
                and calls2000_del == [] and k2000_del == 1999
                and calls2000_after == [] and len(g2000_after.edges()) == 1999
            )
            add("B4-WARM-2000-FILES-LIVE-COUNT",
                "2000 test files: cold parses 2000, warm parses 0, cache equals 2000 live files; deleting one leaves 1999 and parses 0",
                b4_2000_ok,
                f"2000 cold calls={len(calls2000_cold)} cache={k2000_cold} time={t2000_cold:.3f}s; "
                f"warm calls={calls2000_warm} cache={k2000_warm} time={t2000_warm:.3f}s edges={len(g2000_warm.edges())}; "
                f"after delete one build calls={calls2000_del} cache={k2000_del} time={t2000_del:.3f}s; "
                f"next warm calls={calls2000_after} edges={len(g2000_after.edges())}.")
            detail["B4_2000"] = {"cold_calls": len(calls2000_cold), "cold_seconds": t2000_cold,
                                  "warm_calls": len(calls2000_warm), "warm_seconds": t2000_warm,
                                  "cache": k2000_cold, "after_delete_cache": k2000_del,
                                  "after_delete_calls": calls2000_del}

            # Prune safety: two sibling trees with the same test file name.
            base_s1 = make_base(root, "b4-sibling-1", {"test_shared.py": simple_test},
                                {"alpha.py": alpha_src})
            base_s2 = make_base(root, "b4-sibling-2", {"test_shared.py": simple_test},
                                {"alpha.py": alpha_src})
            symbol_graph._SCAN_CACHE.clear()
            gs1_cold, s1_cold, _ = counting_build(base_s1)
            gs2_cold, s2_cold, _ = counting_build(base_s2)
            gs1_warm, s1_warm, _ = counting_build(base_s1)
            gs2_warm, s2_warm, _ = counting_build(base_s2)
            keys_both = sorted(k[0] for k in cache_entries())
            (base_s2 / "tests" / "test_shared.py").unlink()
            gs2_del, s2_del, _ = counting_build(base_s2)
            keys_after_s2_del = sorted(k[0] for k in cache_entries())
            gs1_warm2, s1_warm2, _ = counting_build(base_s1)
            sibling_ok = (
                len(keys_both) == 2
                and s1_warm == [] and s2_warm == []
                and gs1_warm.pairs == [("alpha", "one")] and gs2_warm.pairs == [("alpha", "one")]
                and gs2_del.pairs == [] and s2_del == []
                and keys_after_s2_del == [str((base_s1 / "tests" / "test_shared.py").resolve())]
                and s1_warm2 == [] and gs1_warm2.who_calls("alpha", "one") == ["tests.test_shared.T.test_one"]
            )
            add("PRUNE-SIBLING-TREES-SAME-NAME",
                "Two sibling trees with the same test_shared.py both keep their live entries; deleting one tree's file keeps the other live entry and warm build",
                sibling_ok,
                f"keys after both cold={keys_both}; warm calls tree1/tree2={s1_warm}/{s2_warm}; "
                f"after delete tree2 key names={[Path(k).name for k in keys_after_s2_del]} "
                f"(resolved parent={[Path(k).parent.name for k in keys_after_s2_del]}); "
                f"tree1 warm after tree2 delete calls={s1_warm2} callers={gs1_warm2.who_calls('alpha', 'one')}.")
            detail["PRUNE_SIBLING"] = {"keys_both": keys_both,
                                        "after_delete": keys_after_s2_del,
                                        "tree1_warm_calls": s1_warm2}

            # Prune safety: nested tree live entry.
            outer = make_base(root, "b4-nested-outer", {"test_outer.py": simple_test},
                              {"alpha.py": alpha_src})
            inner = outer / "inner" / "naroth"
            (inner / "naroth_cli").mkdir(parents=True)
            (inner / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
            (inner / "naroth_cli" / "alpha.py").write_text(alpha_src, encoding="utf-8")
            (inner / "tests").mkdir()
            (inner / "tests" / "test_inner.py").write_text(simple_test, encoding="utf-8")
            symbol_graph._SCAN_CACHE.clear()
            gi_cold, inner_cold, _ = counting_build(inner)
            ki_cold = sorted(Path(k[0]).name for k in cache_entries())
            go_cold, outer_cold, _ = counting_build(outer)
            ki_after_outer = sorted(Path(k[0]).name for k in cache_entries())
            inner_live_present_after_outer = str(
                (inner / "tests" / "test_inner.py").resolve()
            ) in [k[0] for k in cache_entries()]
            gi_warm, inner_warm, _ = counting_build(inner)
            nested_ok = (
                ki_cold == ["test_inner.py"] and len(outer_cold) == 1
                and ki_after_outer == ["test_inner.py", "test_outer.py"]
                and inner_live_present_after_outer
                and inner_warm == []
            )
            add("PRUNE-NESTED-TREE-LIVE-ENTRY",
                "Prune keeps a live cache entry of a nested tree; rebuilding the outer tree must not drop the inner tree's live entry",
                nested_ok,
                f"inner cold cache names={ki_cold}; after outer build cache names={ki_after_outer}; "
                f"inner live key present after outer build={inner_live_present_after_outer}; "
                f"inner warm build parse calls={inner_warm} (expected [] if kept, re-parse count={len(inner_warm)}). "
                f"symbol_graph.py:244-254 prunes against the resolved (base / 'tests') scan root.")
            detail["PRUNE_NESTED"] = {"inner_cold_names": ki_cold,
                                       "after_outer_names": ki_after_outer,
                                       "inner_warm_calls": inner_warm}

            # Prune with a symlinked tests directory pointing outside the base.
            sym_root = root / "b4-symlink-testsdir"
            sym_base = sym_root / "naroth"
            (sym_base / "naroth_cli").mkdir(parents=True)
            (sym_base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
            (sym_base / "naroth_cli" / "alpha.py").write_text(alpha_src, encoding="utf-8")
            ext_tests = root / "b4-external-tests"
            ext_tests.mkdir(parents=True)
            (ext_tests / "test_linked.py").write_text(simple_test, encoding="utf-8")
            (sym_base / "tests").symlink_to(ext_tests, target_is_directory=True)
            symbol_graph._SCAN_CACHE.clear()
            gsym_cold, sym_cold, _ = counting_build(sym_base)
            sym_keys_cold = sorted(k[0] for k in cache_entries())
            (ext_tests / "test_linked.py").unlink()
            gsym_after, sym_after, _ = counting_build(sym_base)
            sym_keys_after = sorted(k[0] for k in cache_entries())
            sym_live = sorted(p.name for p in ext_tests.glob("test_*.py"))
            sym_ok = (
                len(sym_cold) == 1 and len(sym_keys_cold) == 1
                and gsym_cold.who_calls("alpha", "one") == ["tests.test_linked.T.test_one"]
                and len(sym_keys_after) == 0 and sym_live == []
                and sym_after == [] and gsym_after.pairs == [] and gsym_after.edges() == []
            )
            add("PRUNE-SYMLINKED-TESTS-DIR",
                "A symlinked tests directory is pruned when its test file is deleted through the symlink (resolved external key must not stay stale)",
                sym_ok,
                f"tests dir is symlink to external dir; cold cache keys={sym_keys_cold} calls={sym_cold}; "
                f"after deleting test_linked.py through the symlink live files={sym_live} build calls={sym_after} "
                f"cache keys={sym_keys_after} (expected 0); pairs={gsym_after.pairs}; edges={gsym_after.edges()}. "
                f"symbol_graph.py:244-254 now prunes keys under (base / 'tests').resolve().")
            detail["PRUNE_SYMLINK_TESTS_DIR"] = {"cold_keys": sym_keys_cold,
                                                  "after_delete_keys": sym_keys_after,
                                                  "live_files": sym_live}

            # A symlinked test file is not a live test file for _test_file_paths.
            sym_file_root = root / "b4-symlink-file"
            sym_file_base = make_base(sym_file_root, "naroth", {}, {"alpha.py": alpha_src})
            external_target = root / "b4-external-target.py"
            external_target.write_text(simple_test, encoding="utf-8")
            (sym_file_base / "tests" / "test_link.py").symlink_to(external_target)
            symbol_graph._SCAN_CACHE.clear()
            gsf, sf_calls, _ = counting_build(sym_file_base)
            sf_paths = gap_discovery._test_file_paths(sym_file_base)
            sym_file_ok = (
                sf_paths == [] and sf_calls == [] and len(cache_entries()) == 0
                and gsf.pairs == []
            )
            add("PRUNE-SYMLINK-TEST-FILE-IGNORED",
                "A symlinked test_*.py file is not scanned by _test_file_paths, so it adds no cache entry and no live entry is dropped",
                sym_file_ok,
                f"_test_file_paths={sf_paths}; build parse calls={sf_calls}; cache entries={len(cache_entries())}; pairs={gsf.pairs}.")
            detail["PRUNE_SYMLINK_TEST_FILE"] = {"paths": [str(p) for p in sf_paths],
                                                  "calls": sf_calls,
                                                  "cache": len(cache_entries())}

            # ================= CLAIM 2: B5 FULL CALL SITES =================
            five_source = (
                "import unittest\n"
                "from naroth_cli import alpha\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_plain(self):\n"
                "        self.assertEqual(alpha.one(), 1)\n"
                "    def test_ref(self):\n"
                "        fn = alpha.one\n"
                "        self.assertEqual(fn(), 1)\n"
                "    def test_string(self):\n"
                "        text = \"from naroth_cli import alpha\\nalpha.one()\"\n"
                "        self.assertEqual(len(text), 38)\n"
                "    def test_nested(self):\n"
                "        def inner():\n"
                "            return alpha.one()\n"
                "        self.assertEqual(inner(), 1)\n"
                "    def test_lambda(self):\n"
                "        fn = lambda: alpha.one()\n"
                "        self.assertEqual(fn(), 1)\n"
            )
            five = [
                "tests.test_a.T.test_lambda",
                "tests.test_a.T.test_nested",
                "tests.test_a.T.test_plain",
                "tests.test_a.T.test_ref",
                "tests.test_a.T.test_string",
            ]
            base_b5 = make_base(root, "b5-five", {"test_a.py": five_source},
                                {"alpha.py": alpha_src})
            symbol_graph._SCAN_CACHE.clear()
            gb5_cold, b5_cold_calls, b5_cold_time = counting_build(base_b5)
            fresh_pairs_b5, fresh_edges_b5 = expected_graph(base_b5)
            fresh_callers_b5 = sorted({
                site["test_id"] for site in gap_discovery.test_call_sites(base_b5)
                if site.get("module") == "alpha" and site.get("name") == "one"
            })
            b5_cold_ok = (
                gb5_cold.pairs == [("alpha", "one")]
                and gb5_cold.who_calls("alpha", "one") == five
                and gb5_cold.edges() == fresh_edges_b5
                and fresh_edges_b5 == [("alpha", "one", caller) for caller in five]
                and fresh_callers_b5 == five
                and b5_cold_calls.count("test_a.py") == 1
            )
            add("B5-COLD-BUILD-FIVE-CALLERS",
                "Cold default build returns all five caller kinds (plain, ref, string, nested, lambda) and matches fresh probe call sites",
                b5_cold_ok,
                f"cold file parse count={b5_cold_calls.count('test_a.py')} all parse names={b5_cold_calls}; "
                f"pairs={gb5_cold.pairs}; who_calls={gb5_cold.who_calls('alpha', 'one')}; "
                f"fresh probe callers={fresh_callers_b5}; graph edges={gb5_cold.edges()}; "
                f"fresh edges={fresh_edges_b5}; time={b5_cold_time:.3f}s.")
            detail["B5_COLD"] = {"parse_calls": b5_cold_calls,
                                  "who_calls": gb5_cold.who_calls("alpha", "one"),
                                  "fresh_callers": fresh_callers_b5,
                                  "edges": gb5_cold.edges(),
                                  "seconds": b5_cold_time}

            gb5_warm, b5_warm_calls, b5_warm_time = counting_build(base_b5)
            pairs_b5, sites_b5 = symbol_graph.gap_data(base_b5)
            conv_callers = symbol_graph.who_calls(base_b5, "alpha", "one")
            doc = symbol_graph.__doc__ or ""
            gap_doc = symbol_graph.gap_data.__doc__ or ""
            b5_warm_ok = (
                b5_warm_calls == []
                and gb5_warm.who_calls("alpha", "one") == five
                and gb5_warm.edges() == gb5_cold.edges()
                and ("alpha", "one") in pairs_b5
                and {
                    item["test_id"] for item in sites_b5
                    if (item.get("module"), item.get("name")) == ("alpha", "one")
                } == set(five)
                and conv_callers == five
                and "deleted or renamed away" in doc
                and "full call sites" in doc
                and "nested scopes, references, and embedded Python strings" in gap_doc
            )
            add("B5-WARM-BUILD-FIVE-CALLERS",
                "Cached default build parses 0 files and returns all five caller kinds; gap_data and who_calls return them; docstrings describe full call sites",
                b5_warm_ok,
                f"warm parse calls={b5_warm_calls} time={b5_warm_time:.3f}s; "
                f"warm who_calls={gb5_warm.who_calls('alpha', 'one')}; warm edges == cold edges={gb5_warm.edges() == gb5_cold.edges()}; "
                f"gap_data sites for alpha.one={sorted({item['test_id'] for item in sites_b5 if (item.get('module'), item.get('name')) == ('alpha', 'one')})}; "
                f"symbol_graph.who_calls convenience={conv_callers}; docstring checks="
                f"{'deleted or renamed away' in doc}/{'full call sites' in doc}/"
                f"{'nested scopes, references, and embedded Python strings' in gap_doc}.")
            detail["B5_WARM"] = {"parse_calls": b5_warm_calls,
                                  "who_calls": gb5_warm.who_calls("alpha", "one"),
                                  "gap_sites": sorted({
                                      item["test_id"] for item in sites_b5
                                      if (item.get("module"), item.get("name")) == ("alpha", "one")
                                  }),
                                  "seconds": b5_warm_time}

            # Non-strict-only pair: full call sites exist, but called_functions has no pair.
            two_src = "def two():\n    return 2\n"
            nonstrict_source = (
                "import unittest\n"
                "from naroth_cli import alpha\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_nested(self):\n"
                "        def inner():\n"
                "            return alpha.two()\n"
                "        self.assertEqual(inner(), 2)\n"
                "    def test_lambda(self):\n"
                "        fn = lambda: alpha.two()\n"
                "        self.assertEqual(fn(), 2)\n"
                "    def test_ref(self):\n"
                "        fn = alpha.two\n"
                "        self.assertEqual(fn(), 2)\n"
                "    def test_string(self):\n"
                "        text = \"from naroth_cli import alpha\\nalpha.two()\"\n"
                "        self.assertEqual(len(text), 38)\n"
            )
            base_non = make_base(root, "b5-nonstrict", {"test_a.py": nonstrict_source},
                                 {"alpha.py": two_src})
            symbol_graph._SCAN_CACHE.clear()
            gnon_cold, non_cold_calls, _ = counting_build(base_non)
            non_fresh_sites = sorted({
                (str(site.get("module")).strip(), str(site.get("name")).strip(),
                 str(site.get("test_id")).strip())
                for site in gap_discovery.test_call_sites(base_non)
                if isinstance(site, dict)
            })
            non_callers_fresh = sorted({
                site["test_id"] for site in gap_discovery.test_call_sites(base_non)
                if site.get("module") == "alpha" and site.get("name") == "two"
            })
            non_pairs, _ = symbol_graph.gap_data(base_non)
            non_who = gnon_cold.who_calls("alpha", "two")
            non_doc = symbol_graph.__doc__ or ""
            nonstrict_gap = (
                gnon_cold.pairs == []
                and non_who == []
                and non_callers_fresh == [
                    "tests.test_a.T.test_lambda",
                    "tests.test_a.T.test_nested",
                    "tests.test_a.T.test_ref",
                    "tests.test_a.T.test_string",
                ]
                and len([s for s in non_fresh_sites
                         if s[0] == "alpha" and s[1] == "two"]) == 4
            )
            known_limit_text = non_doc.split("Known limit:", 1)[-1].lower()
            nonstrict_doc_limit = (
                "nested ``def``" in known_limit_text and "``lambda``" in known_limit_text
            )
            nonstrict_doc_complete = (
                "reference-only" in known_limit_text
                and "embedded-string-only" in known_limit_text
                and "nested ``def``" in known_limit_text
                and "``lambda``" in known_limit_text
                and "``who_calls`` returns ``[]``" in known_limit_text
                and "false negative" in known_limit_text
            )
            nonstrict_ok = (
                nonstrict_gap and nonstrict_doc_complete
            )
            add("B5-NONSTRICT-ONLY-PAIR",
                "A pair called only by nested/lambda/reference/string calls has full probe sites but no called_functions pair, so who_calls returns []; the docstring's known limit must name nested def, lambda, reference-only, and embedded-string-only callers",
                nonstrict_ok,
                f"fresh probe callers for alpha.two={non_callers_fresh}; fresh probe call sites for alpha.two="
                f"{ [s for s in non_fresh_sites if s[0] == 'alpha' and s[1] == 'two'] }; "
                f"called_functions pairs={non_pairs}; build pairs={gnon_cold.pairs}; build who_calls={non_who}; "
                f"parse calls={non_cold_calls}; known-limit mentions nested def/lambda={nonstrict_doc_limit}; "
                f"known limit names all four kinds plus who_calls [] and false negative={nonstrict_doc_complete}; "
                f"symbol_graph.py:26-33.");
            detail["B5_NONSTRICT"] = {"fresh_callers": non_callers_fresh,
                                       "fresh_sites": non_fresh_sites,
                                       "called_pairs": sorted(non_pairs),
                                       "who_calls": non_who}

            # ================= CLAIM 3: CALLERS INTO PLAN =================
            copy_min = make_theme_copy(root, "r95-minimal-selfdev")
            base_min = copy_min / "naroth"
            home_min = root / "r95-minimal-home"
            home_min.mkdir()
            events: list[dict] = []
            watched = {
                core.run_task.__code__: "core.run_task",
                native_planner.plan.__code__: "native_planner.plan",
                selfdev._attempt_known_gap.__code__: "selfdev._attempt_known_gap",
                symbol_graph.SymbolGraph.who_calls.__code__: "SymbolGraph.who_calls",
                core.run_task.__globals__["native_mod"]._clean_callers.__code__: "native_planner._clean_callers",
            }

            def profile(frame, event, arg):
                if event == "call":
                    name = watched.get(frame.f_code)
                    if name:
                        loc = frame.f_locals
                        item = {"fn": name}
                        if "callers" in loc:
                            item["callers"] = loc.get("callers")
                        if name == "SymbolGraph.who_calls":
                            item["module"] = loc.get("module")
                            item["function"] = loc.get("function")
                        events.append(item)

            sys.setprofile(profile)
            t0 = time.perf_counter()
            try:
                result_min = selfdev.self_develop(
                    naroth_dir=base_min, home=home_min, level="Smart",
                )
            finally:
                sys.setprofile(None)
            min_seconds = time.perf_counter() - t0
            runs_min = sorted((copy_min / ".git" / "naroth-runs").iterdir())
            report_min = json.loads((runs_min[-1] / "report.json").read_text(encoding="utf-8"))
            rows_min = dict(theme.step_rows(report_min))
            plan_row_min = rows_min.get("plan", "")
            rendered_min = theme.render_task_report(
                report_min, level=report_min.get("level") or "Smart", color=False, width=80,
            )
            formatted_min = selfdev.format_self_develop(result_min, "Smart")
            native_events = [e for e in events if e["fn"] == "native_planner.plan"]
            core_events = [e for e in events if e["fn"] == "core.run_task"]
            who_events = [e for e in events if e["fn"] == "SymbolGraph.who_calls"]
            planner_report = report_min.get("planner") or {}
            expected_callers = ["tests.test_theme_fg.T.test_fg"]
            min_ok = (
                result_min.get("status") == "passed_unverified"
                and result_min.get("gap") == "theme-fg-operator-regression"
                and result_min.get("strategy") == "example-repair"
                and result_min.get("callers") == expected_callers
                and result_min.get("real_pass") is True
                and result_min.get("gap_closed") is True
                and result_min.get("applied") is True
                and result_min.get("changed_files") == ["naroth/naroth_cli/theme.py"]
                and "2 counted calls" in str(result_min.get("call_count_detail") or "")
                and planner_report.get("callers") == expected_callers
                and planner_report.get("step_cap") == 4
                and isinstance(planner_report.get("steps"), int) and planner_report["steps"] <= 4
                and planner_report.get("strategy") == "example-repair"
                and plan_row_min.find("callers: tests.test_theme_fg.T.test_fg") >= 0
                and plan_row_min.find("step cap=4") >= 0
                and "callers" in rendered_min
                and "tests.test_theme_fg.T.test_fg" in rendered_min
                and "tests.test_theme_fg.T.test_fg" in formatted_min
                and len(native_events) == 1
                and native_events[0].get("callers") == expected_callers
                and any(e.get("callers") == expected_callers for e in core_events)
                and any(e.get("module") == "theme" and e.get("function") == "_fg" for e in who_events)
            )
            add("CALLERS-REAL-SELFDEV-AND-REPORT",
                "Real self_develop on a fresh theme copy passes callers through who_calls -> _attempt_known_gap -> core.run_task -> native_planner.plan, report.planner.callers, plan row, rendered report",
                min_ok,
                f"minutes={min_seconds:.2f}s status={result_min.get('status')} gap={result_min.get('gap')} "
                f"strategy={result_min.get('strategy')} callers={result_min.get('callers')} "
                f"real_pass/gap_closed/applied={result_min.get('real_pass')}/{result_min.get('gap_closed')}/{result_min.get('applied')} "
                f"changed={result_min.get('changed_files')} call_count_detail={result_min.get('call_count_detail')!r}; "
                f"report.planner callers={planner_report.get('callers')} step_cap={planner_report.get('step_cap')} "
                f"steps={planner_report.get('steps')} attempts={planner_report.get('attempts')}; "
                f"plan row={plan_row_min!r}; rendered has callers row={any('callers' in line for line in rendered_min.splitlines())}; "
                f"formatted contains caller={'tests.test_theme_fg.T.test_fg' in formatted_min}; "
                f"events native={native_events} core={core_events[:3]} who_calls={who_events[:2]}.")
            detail["CALLERS_MINIMAL"] = {
                "seconds": min_seconds,
                "status": result_min.get("status"),
                "gap": result_min.get("gap"),
                "strategy": result_min.get("strategy"),
                "callers": result_min.get("callers"),
                "real_pass": result_min.get("real_pass"),
                "gap_closed": result_min.get("gap_closed"),
                "applied": result_min.get("applied"),
                "changed_files": result_min.get("changed_files"),
                "call_count_detail": result_min.get("call_count_detail"),
                "probe_detail": result_min.get("probe_detail"),
                "planner_callers": planner_report.get("callers"),
                "step_cap": planner_report.get("step_cap"),
                "steps": planner_report.get("steps"),
                "attempts": planner_report.get("attempts"),
                "plan_row": plan_row_min,
                "rendered": rendered_min,
                "formatted": formatted_min,
                "events": events,
                "report": report_min,
            }

            # Native plan accepts callers and step cap; callers are metadata only.
            repo_calc = make_repo_fixture(
                root, "r95-plan-callers",
                "def add(a, b):\n    return a - b\n",
                "import unittest\nfrom calc import add\n\n"
                "class CalcTests(unittest.TestCase):\n"
                "    def test_add(self):\n"
                "        self.assertEqual(add(2, 3), 5)\n",
            )
            many = [
                "tests.test_calc.CalcTests.test_add",
                " tests.test_calc.CalcTests.test_add ",
                "tests.test_calc.CalcTests.test_other",
                "bad\x00id",
                "x" * 250,
            ]
            plan_with = native_planner.plan(
                repo_calc, "Fix add() so 2 + 3 = 5.", step_budget=40, callers=many,
            )
            plan_without = native_planner.plan(
                repo_calc, "Fix add() so 2 + 3 = 5.", step_budget=40,
            )
            cleaned = native_planner._clean_callers(many)
            max_many = [f"tests.test_calc.CalcTests.test_{i:03d}" for i in range(60)]
            capped = native_planner._clean_callers(max_many)
            same_plan = (
                plan_with.get("status") == plan_without.get("status")
                and plan_with.get("strategy") == plan_without.get("strategy")
                and plan_with.get("steps") == plan_without.get("steps")
                and plan_with.get("plan", {}).get("edits") == plan_without.get("plan", {}).get("edits")
            )
            plan_ok = (
                plan_with.get("status") == "planned"
                and cleaned == ["tests.test_calc.CalcTests.test_add",
                                "tests.test_calc.CalcTests.test_other"]
                and len(capped) == 50
                and plan_with.get("callers") == cleaned
                and plan_with.get("plan", {}).get("callers") == cleaned
                and plan_with.get("step_cap") == 4
                and isinstance(plan_with.get("steps"), int) and plan_with["steps"] <= 4
                and same_plan
            )
            add("CALLERS-PLAN-ACCEPTS-AND-CAPS",
                "native_planner.plan accepts cleaned callers in result and plan, keeps step cap 4, and caller ids do not change the chosen strategy/steps/edits (metadata only)",
                plan_ok,
                f"plan with callers status={plan_with.get('status')} strategy={plan_with.get('strategy')} "
                f"steps={plan_with.get('steps')} step_cap={plan_with.get('step_cap')} callers={plan_with.get('callers')} "
                f"plan.callers={plan_with.get('plan', {}).get('callers')}; without callers strategy/steps={plan_without.get('strategy')}/"
                f"{plan_without.get('steps')}; edits equal={plan_with.get('plan', {}).get('edits') == plan_without.get('plan', {}).get('edits')}; "
                f"_clean_callers test={cleaned}; max-60 clean length={len(capped)}.")
            detail["CALLERS_PLAN"] = {"with": {k: plan_with.get(k) for k in
                                              ("status", "strategy", "steps", "step_cap", "callers")},
                                       "without": {k: plan_without.get(k) for k in
                                                   ("status", "strategy", "steps", "step_cap")},
                                       "cleaned": cleaned, "capped_len": len(capped)}

            # ================= FULL-TREE HONEST-OPEN CASE =================
            # Clean repo at 7038ea86 without added tests or planted regressions:
            # fixture string sites exist for repo.clip and theme._fg, but no strict
            # called_functions pair exists, so SymbolGraph drops them from who_calls.
            symbol_graph._SCAN_CACHE.clear()
            gclean, clean_calls, _ = counting_build(TARGET / "naroth")
            clean_probe = gap_discovery.test_call_sites(TARGET / "naroth")
            clean_repo_callers = gclean.who_calls("repo", "clip")
            clean_theme_callers = gclean.who_calls("theme", "_fg")
            clean_repo_probe = sorted({
                s["test_id"] for s in clean_probe
                if s.get("module") == "repo" and s.get("name") == "clip"
            })
            clean_theme_probe = sorted({
                s["test_id"] for s in clean_probe
                if s.get("module") == "theme" and s.get("name") == "_fg"
            })
            clean_pairs = set(gclean.pairs)
            clean_ok = (
                clean_repo_callers == [] and clean_theme_callers == []
                and len(clean_repo_probe) == 1 and len(clean_theme_probe) == 1
                and ("repo", "clip") not in clean_pairs
                and ("theme", "_fg") not in clean_pairs
            )
            add("CLEAN-REPO-FIXTURE-PAIR-GATING",
                "In the clean repo without added tests, repo.clip and theme._fg have fixture-string probe sites but no strict called_functions pair, so who_calls hides them; the fixture caller appears only when a strict caller adds the pair",
                clean_ok,
                f"clean build parse files={len([c for c in clean_calls if not c.startswith('<embedded>')])} "
                f"who_calls repo.clip={clean_repo_callers} (probe sites={clean_repo_probe}); "
                f"who_calls theme._fg={clean_theme_callers} (probe sites={clean_theme_probe}); "
                f"pairs present repo.clip={('repo','clip') in clean_pairs} theme._fg={('theme','_fg') in clean_pairs}.")
            detail["CLEAN_REPO_GRAPH"] = {
                "parse_files": len([c for c in clean_calls if not c.startswith("<embedded>")]),
                "repo_clip_who_calls": clean_repo_callers,
                "repo_clip_probe_sites": clean_repo_probe,
                "theme_fg_who_calls": clean_theme_callers,
                "theme_fg_probe_sites": clean_theme_probe,
                "pairs_total": len(clean_pairs),
            }
            copy_full = make_full_copy(root, "r95-full-tree-graph", add_round95_test=True)
            base_full = copy_full / "naroth"
            symbol_graph._SCAN_CACHE.clear()
            gfull_cold, full_cold_calls, full_cold_time = counting_build(base_full)
            full_callers = gfull_cold.who_calls("theme", "_fg")
            full_fresh_callers = sorted({
                site["test_id"] for site in gap_discovery.test_call_sites(base_full)
                if site.get("module") == "theme" and site.get("name") == "_fg"
            })
            full_graph_matches = full_callers == full_fresh_callers
            full_fixture_callers = [c for c in full_callers if "test_naroth_cli" in c]
            gfull_warm, full_warm_calls, full_warm_time = counting_build(base_full)
            full_warm_ok = full_warm_calls == [] and gfull_warm.who_calls("theme", "_fg") == full_callers
            # Callers include the fixture mention; add the actual real caller name.
            real_round95_callers = [c for c in full_callers if "test_round95_theme_fg" in c]
            add("FULL-TREE-CALLERS-FIXTURE-MENTIONS",
                "In a full repo copy, default build returns all theme._fg call sites from real tests and fixture strings, including test_naroth_cli.py mentions; warm build parses 0",
                full_graph_matches and full_warm_ok and len(real_round95_callers) == 1
                and len(full_fixture_callers) >= 1,
                f"cold parse calls={len(full_cold_calls)} (unique files={sorted({Path(c).name for c in full_cold_calls if not c.startswith('<')})[:25]}) "
                f"time={full_cold_time:.3f}s; warm calls={full_warm_calls} time={full_warm_time:.3f}s; "
                f"who_calls theme._fg={full_callers}; fresh probe callers={full_fresh_callers}; "
                f"fixture string mention callers={full_fixture_callers}; real added test callers={real_round95_callers}; "
                f"graph matches fresh probe={full_graph_matches}.")
            detail["FULL_TREE_GRAPH"] = {
                                          "parse_calls_total": len(full_cold_calls),
                                          "parse_test_files": sorted({
                                              Path(c).name for c in full_cold_calls
                                              if not c.startswith("<")
                                          }),
                                          "embedded_parse_count": sum(
                                              1 for c in full_cold_calls if c.startswith("<")
                                          ),
                                          "cold_seconds": full_cold_time,
                                          "warm_calls": full_warm_calls,
                                          "warm_seconds": full_warm_time,
                                          "who_calls": full_callers,
                                          "fresh_callers": full_fresh_callers,
                                          "fixture_callers": full_fixture_callers,
                                          "real_callers": real_round95_callers}

            # Measure the call-count gate directly on the full copy after the fix.
            # Break state was in base_full; repair theme._fg to the passing state first.
            theme_full_path = base_full / "naroth_cli" / "theme.py"
            theme_full_text = theme_full_path.read_text(encoding="utf-8")
            theme_full_path.write_text(
                theme_full_text.replace(
                    "return prefix - f\"\\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m\"",
                    "return prefix + f\"\\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m\"",
                    1,
                ),
                encoding="utf-8",
            )
            t0 = time.perf_counter()
            gate_full_open, gate_full_detail = selfdev._call_count_gate(
                base_full, full_callers, ("theme", "_fg"),
            )
            gate_full_seconds = time.perf_counter() - t0
            fixture_ok, fixture_output = gap_discovery._run_unittest_targets(
                base_full, full_fixture_callers,
            )
            fixture_failure_tail = "\n".join(
                (fixture_output or "").splitlines()[-12:]
            )
            t0 = time.perf_counter()
            gate_real_open, gate_real_detail = selfdev._call_count_gate(
                base_full, real_round95_callers, ("theme", "_fg"),
            )
            gate_real_seconds = time.perf_counter() - t0
            # Actual full clean-repo copy run (fresh copy so earlier direct gate did not touch it).
            copy_full_run = make_full_copy(root, "r95-full-tree-run", add_round95_test=True)
            base_full_run = copy_full_run / "naroth"
            home_full = root / "r95-full-tree-home"
            home_full.mkdir()
            t0 = time.perf_counter()
            result_full = selfdev.self_develop(
                naroth_dir=base_full_run, home=home_full, level="Smart",
            )
            full_run_seconds = time.perf_counter() - t0
            runs_full = sorted((copy_full_run / ".git" / "naroth-runs").iterdir())
            report_full = json.loads(
                (runs_full[-1] / "report.json").read_text(encoding="utf-8")
            )
            planner_full = report_full.get("planner") or {}
            rows_full = dict(theme.step_rows(report_full))
            rendered_full = theme.render_task_report(
                report_full, level=report_full.get("level") or "Smart",
                color=False, width=80,
            )
            full_detail_text = str(result_full.get("call_count_detail") or "")
            full_callers_result = list(result_full.get("callers") or [])
            full_run_ok = (
                result_full.get("status") == "passed_unverified"
                and result_full.get("gap") == "theme-fg-operator-regression"
                and result_full.get("real_pass") is True
                and result_full.get("gap_closed") is True
                and result_full.get("applied") is True
                and len(full_callers) == 2
                and len(real_round95_callers) == 1
                and len(full_fixture_callers) >= 1
                and set(full_callers_result) == set(full_callers)
                and gate_full_open is False
                and gate_real_open is False
                and fixture_ok is False
                and all(caller in gate_full_detail for caller in full_callers)
                and "ignored" in gate_full_detail
                and "did not pass" in gate_full_detail
                and "2 counted calls" in gate_full_detail
                and len(full_detail_text) <= 600
                and real_round95_callers[0] in full_detail_text
                and "2 counted calls" in full_detail_text
                and all(caller in full_detail_text for caller in full_fixture_callers)
                and "ignored" in full_detail_text
                and "did not pass" in full_detail_text
                and planner_full.get("step_cap") == 4
                and all(caller in (rows_full.get("plan") or "") for caller in full_callers)
                and "step cap=4" in (rows_full.get("plan") or "")
            )
            add("FULL-TREE-SELFDEV-CALL-COUNT-GATE",
                "Full clean-repo copy self_develop with real test_naroth_cli.py closes the call-count gate with the real caller counted and names the unrelated failing fixture caller as ignored",
                full_run_ok,
                f"full tree callers={full_callers}; direct _call_count_gate with all callers: open={gate_full_open} "
                f"seconds={gate_full_seconds:.2f}s detail={gate_full_detail!r}; with only real caller: open={gate_real_open} "
                f"seconds={gate_real_seconds:.2f}s detail={gate_real_detail!r}; fixture test alone passes={fixture_ok}; "
                f"full self_develop status={result_full.get('status')} gap={result_full.get('gap')} "
                f"callers={result_full.get('callers')} result_callers_match={set(full_callers_result) == set(full_callers)} "
                f"real_pass/gap_closed/applied={result_full.get('real_pass')}/{result_full.get('gap_closed')}/{result_full.get('applied')} "
                f"error={result_full.get('error')!r} call_count_detail={full_detail_text!r} "
                f"call_count_detail_len={len(full_detail_text)} seconds={full_run_seconds:.2f}s "
                f"report.planner.callers={planner_full.get('callers')} step_cap={planner_full.get('step_cap')} "
                f"steps={planner_full.get('steps')} plan_row={rows_full.get('plan', '')!r} "
                f"rendered_has_fixture={'test_naroth_cli' in rendered_full} rendered_has_real="
                f"{real_round95_callers[0] in rendered_full}.")
            detail["FULL_TREE_CALL_COUNT"] = {
                "full_callers": full_callers,
                "callers_result": full_callers_result,
                "call_count_detail_len": len(full_detail_text),
                "fixture_test_passed": fixture_ok,
                "fixture_failure_tail": fixture_failure_tail,
                "gate_full_open": gate_full_open,
                "gate_full_detail": gate_full_detail,
                "gate_full_seconds": gate_full_seconds,
                "gate_real_open": gate_real_open,
                "gate_real_detail": gate_real_detail,
                "gate_real_seconds": gate_real_seconds,
                "full_run_seconds": full_run_seconds,
                "result": {k: result_full.get(k) for k in (
                    "status", "gap", "strategy", "callers", "real_pass", "gap_closed",
                    "applied", "changed_files", "error", "probe_detail", "call_count_detail",
                    "recorded_skills",
                )},
                "planner": {k: planner_full.get(k) for k in (
                    "callers", "step_cap", "steps", "attempts", "strategy", "status",
                )},
                "plan_row": rows_full.get("plan", ""),
                "rendered": rendered_full,
                "report": report_full,
            }

            # ================= R96 CALL-COUNT GATE HONESTY =================
            gate_base = make_base(root, "r96-gate-honesty", {
                "test_fail.py": (
                    "import unittest\n"
                    "from naroth_cli import alpha\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_fail(self):\n"
                    "        self.assertEqual(alpha.one(), 2)\n"
                ),
                "test_no_call.py": (
                    "import unittest\n"
                    "from naroth_cli import alpha\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_no_call(self):\n"
                    "        self.assertIs(alpha.one, alpha.one)\n"
                ),
                "test_real.py": (
                    "import unittest\n"
                    "from naroth_cli import alpha\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_real(self):\n"
                    "        self.assertEqual(alpha.one(), 1)\n"
                ),
                "test_error.py": (
                    "import unittest\n"
                    "from naroth_cli import alpha\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_error(self):\n"
                    "        raise RuntimeError('boom in caller test')\n"
                ),
                "test_wrapped_fail.py": (
                    "import unittest\n"
                    "from naroth_cli import alpha\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_wrapped_fail(self):\n"
                    "        self.assertIsNone(getattr(alpha.one, '__wrapped__', None))\n"
                    "        self.assertEqual(alpha.one(), 1)\n"
                ),
            }, {"alpha.py": alpha_src})
            failure = "tests.test_fail.T.test_fail"
            no_call = "tests.test_no_call.T.test_no_call"
            real = "tests.test_real.T.test_real"
            error_test = "tests.test_error.T.test_error"
            wrapped_fail = "tests.test_wrapped_fail.T.test_wrapped_fail"
            t0 = time.perf_counter()
            open_fn, detail_fn = selfdev._call_count_gate(gate_base, [failure, no_call], ("alpha", "one"))
            open_nf, detail_nf = selfdev._call_count_gate(gate_base, [no_call, failure], ("alpha", "one"))
            zero_seconds = time.perf_counter() - t0
            honesty_open_ok = (
                open_fn is True and open_nf is True
                and all(x in detail_fn for x in (failure, no_call, "ignored", "did not pass", "saw no call"))
                and all(x in detail_nf for x in (failure, no_call, "ignored", "did not pass", "saw no call"))
                and "passes with" not in detail_fn and "passes with" not in detail_nf
            )
            add("GATE-HONESTY-FAILING-PLUS-ZERO-CALL-OPEN",
                "A failing caller plus a passing caller with 0 counted calls keeps the gap open and names both as ignored with reasons, in either order",
                honesty_open_ok,
                f"[failure, no_call] open={open_fn} detail={detail_fn!r}; "
                f"[no_call, failure] open={open_nf} detail={detail_nf!r}; seconds={zero_seconds:.2f}s.")
            detail["GATE_HONESTY_OPEN"] = {"fn": [open_fn, detail_fn], "nf": [open_nf, detail_nf],
                                           "seconds": zero_seconds}
            t0 = time.perf_counter()
            open_fr, detail_fr = selfdev._call_count_gate(gate_base, [failure, real], ("alpha", "one"))
            open_nr, detail_nr = selfdev._call_count_gate(gate_base, [no_call, real], ("alpha", "one"))
            open_fnr, detail_fnr = selfdev._call_count_gate(gate_base, [failure, no_call, real], ("alpha", "one"))
            close_seconds = time.perf_counter() - t0
            honesty_close_ok = (
                open_fr is False and open_nr is False and open_fnr is False
                and all(x in detail_fr for x in (real, failure, "1 counted call", "ignored", "did not pass"))
                and all(x in detail_nr for x in (real, no_call, "1 counted call", "ignored", "saw no call"))
                and all(x in detail_fnr for x in (real, failure, no_call, "1 counted call", "ignored", "did not pass", "saw no call"))
            )
            add("GATE-HONESTY-FAILING-PLUS-ONE-CALL-CLOSES",
                "A failing caller plus a passing caller with 1 counted call closes the gap, names the counted caller, and names ignored callers with reasons",
                honesty_close_ok,
                f"[failure, real] open={open_fr} detail={detail_fr!r}; "
                f"[no_call, real] open={open_nr} detail={detail_nr!r}; "
                f"[failure, no_call, real] open={open_fnr} detail={detail_fnr!r}; seconds={close_seconds:.2f}s.")
            detail["GATE_HONESTY_CLOSE"] = {"fr": [open_fr, detail_fr], "nr": [open_nr, detail_nr],
                                            "fnr": [open_fnr, detail_fnr], "seconds": close_seconds}
            t0 = time.perf_counter()
            open_err, detail_err = selfdev._call_count_gate(gate_base, [error_test], ("alpha", "one"))
            open_wrap, detail_wrap = selfdev._call_count_gate(gate_base, [wrapped_fail], ("alpha", "one"))
            open_empty, detail_empty = selfdev._call_count_gate(gate_base, [], ("alpha", "one"))
            open_onlyfail, detail_onlyfail = selfdev._call_count_gate(gate_base, [failure], ("alpha", "one"))
            edge_seconds = time.perf_counter() - t0
            honesty_edges_ok = (
                open_err is True and error_test in detail_err and "ignored" in detail_err and "did not pass" in detail_err
                and open_wrap is True and wrapped_fail in detail_wrap and "ignored" in detail_wrap
                and "did not pass with the call-count wrapper" in detail_wrap
                and open_empty is True and "no unittest caller was found" in detail_empty
                and open_onlyfail is True and failure in detail_onlyfail and "ignored" in detail_onlyfail
            )
            add("GATE-HONESTY-ERROR-WRAPPER-EMPTY-OPEN",
                "An erroring caller, a caller that fails only under the wrapper, an empty caller list, and a single failing caller all keep the gap open with a named reason",
                honesty_edges_ok,
                f"error open={open_err} detail={detail_err!r}; wrapper-fail open={open_wrap} detail={detail_wrap!r}; "
                f"empty open={open_empty} detail={detail_empty!r}; single-failure open={open_onlyfail} "
                f"detail={detail_onlyfail!r}; seconds={edge_seconds:.2f}s.")
            detail["GATE_HONESTY_EDGES"] = {"error": [open_err, detail_err], "wrap": [open_wrap, detail_wrap],
                                            "empty": [open_empty, detail_empty], "onlyfail": [open_onlyfail, detail_onlyfail],
                                            "seconds": edge_seconds}
            t0 = time.perf_counter()
            invalid_caller = "tests.nope.T.test_x"
            open_inv, detail_inv = selfdev._call_count_gate(gate_base, [invalid_caller], ("alpha", "one"))
            open_inv_real, detail_inv_real = selfdev._call_count_gate(
                gate_base, [invalid_caller, real], ("alpha", "one"),
            )
            inv_seconds = time.perf_counter() - t0
            invalid_ok = (
                open_inv is True and invalid_caller in detail_inv
                and "ignored" in detail_inv and "did not pass" in detail_inv
                and open_inv_real is False and real in detail_inv_real
                and "1 counted call" in detail_inv_real and invalid_caller in detail_inv_real
                and "ignored" in detail_inv_real
            )
            add("GATE-HONESTY-INVALID-CALLER-OPEN",
                "An unloadable caller id keeps the gap open when alone and is named ignored when a real counted caller also exists",
                invalid_ok,
                f"[invalid] open={open_inv} detail={detail_inv!r}; [invalid, real] open={open_inv_real} "
                f"detail={detail_inv_real!r}; seconds={inv_seconds:.2f}s.")
            detail["GATE_HONESTY_INVALID"] = {"invalid": [open_inv, detail_inv],
                                              "invalid_real": [open_inv_real, detail_inv_real],
                                              "seconds": inv_seconds}
            t0 = time.perf_counter()
            open_rf, detail_rf = selfdev._call_count_gate(gate_base, [real, failure], ("alpha", "one"))
            rf_seconds = time.perf_counter() - t0
            later_failure_named = failure in detail_rf
            add("GATE-HONESTY-CLOSING-CALLER-SHORT-CIRCUIT",
                "When a counted passing caller comes before a failing caller, the gate closes; record whether the later failing caller is run and named",
                open_rf is False and real in detail_rf and "1 counted call" in detail_rf,
                f"[real, failure] open={open_rf} detail={detail_rf!r}; later failing caller named={later_failure_named}; "
                f"seconds={rf_seconds:.2f}s. The loop returns after the first counted pass, so callers after it are not run.")
            detail["GATE_ORDER"] = {"open": open_rf, "detail": detail_rf,
                                    "later_failure_named": later_failure_named,
                                    "seconds": rf_seconds}
            selfdev_src = (TARGET / "naroth" / "naroth_cli" / "selfdev.py").read_text(encoding="utf-8")
            clip_600_hits = selfdev_src.count("call_count_detail, 600")
            fmt_600_hits = selfdev_src.count("_clean_text(data.get('call_count_detail'), 600)")
            long_detail = selfdev._clean_text("A" * 800, 600)
            clip_ok = (
                clip_600_hits == 1 and fmt_600_hits == 1
                and len(long_detail) == 600 and long_detail.endswith("...")
                and len(full_detail_text) <= 600
            )
            add("CALL-COUNT-DETAIL-CLIP-600",
                "call_count_detail is clipped to 600 characters in the self_develop result and in format_self_develop; an 800-char input clips to 600",
                clip_ok,
                f"source clip hits={clip_600_hits} format clip hits={fmt_600_hits}; "
                f"_clean_text(800 chars, 600) length={len(long_detail)} ends_with_ellipsis={long_detail.endswith('...')}; "
                f"full-tree result detail length={len(full_detail_text)}; direct multi-ignored detail length={len(detail_fnr)}.")
            detail["CLIP_600"] = {"source_hits": clip_600_hits, "format_hits": fmt_600_hits,
                                  "clean_len": len(long_detail), "full_tree_len": len(full_detail_text),
                                  "direct_fnr_len": len(detail_fnr)}
            edge_outer = make_base(root, "r96-nested-under-tests",
                                   {"test_outer.py": simple_test},
                                   {"alpha.py": alpha_src})
            edge_inner = edge_outer / "tests" / "inner" / "naroth"
            (edge_inner / "naroth_cli").mkdir(parents=True)
            (edge_inner / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
            (edge_inner / "naroth_cli" / "alpha.py").write_text(alpha_src, encoding="utf-8")
            (edge_inner / "tests").mkdir()
            (edge_inner / "tests" / "test_inner.py").write_text(simple_test, encoding="utf-8")
            symbol_graph._SCAN_CACHE.clear()
            gedge_i, _, _ = counting_build(edge_inner)
            gedge_o, _, _ = counting_build(edge_outer)
            edge_inner_key = str((edge_inner / "tests" / "test_inner.py").resolve())
            edge_key_present = edge_inner_key in [k[0] for k in cache_entries()]
            edge_cache_after_outer = sorted(Path(k[0]).name for k in cache_entries())
            gedge_warm, edge_warm_calls, _ = counting_build(edge_inner)
            edge_ok = edge_key_present and edge_warm_calls == []
            add("PRUNE-NESTED-TREE-UNDER-OUTER-TESTS",
                "A nested tree whose tests directory is physically under the outer tests directory keeps its live key after the outer scan",
                edge_ok,
                f"inner cold callers={gedge_i.who_calls('alpha', 'one')}; outer cold callers={gedge_o.who_calls('alpha', 'one')}; "
                f"inner live key present after outer build={edge_key_present}; inner warm parse calls={edge_warm_calls}; "
                f"cache names after outer={edge_cache_after_outer}. "
                f"The outer prune root is (base / 'tests').resolve(), which contains a nested tree placed under tests/.",
                outcome=None if edge_ok else "LIMIT")
            detail["PRUNE_NESTED_UNDER_TESTS"] = {"key_present": edge_key_present,
                                                  "warm_calls": edge_warm_calls,
                                                  "cache_names": edge_cache_after_outer}
            ret_root = root / "r96-symlink-retarget"
            ret_ext_a = ret_root / "ext-a"
            ret_ext_b = ret_root / "ext-b"
            ret_ext_a.mkdir(parents=True)
            ret_ext_b.mkdir(parents=True)
            ret_base = ret_root / "naroth"
            (ret_base / "naroth_cli").mkdir(parents=True)
            (ret_base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
            (ret_base / "naroth_cli" / "alpha.py").write_text(alpha_src, encoding="utf-8")
            (ret_ext_a / "test_a.py").write_text(simple_test, encoding="utf-8")
            (ret_ext_b / "test_b.py").write_text(simple_test, encoding="utf-8")
            (ret_base / "tests").symlink_to(ret_ext_a, target_is_directory=True)
            symbol_graph._SCAN_CACHE.clear()
            counting_build(ret_base)
            ret_keys_a = sorted(Path(k[0]).name for k in cache_entries())
            (ret_base / "tests").unlink()
            (ret_base / "tests").symlink_to(ret_ext_b, target_is_directory=True)
            counting_build(ret_base)
            ret_keys_b = sorted(Path(k[0]).name for k in cache_entries())
            ret_live = sorted(p.name for p in ret_ext_b.glob("test_*.py"))
            ret_ok = ret_keys_b == ret_live
            add("PRUNE-SYMLINK-RETARGET-OLD-KEY",
                "After retargeting a symlinked tests directory to a new external directory, cache keys match the new live test files",
                ret_ok,
                f"keys after first build={ret_keys_a}; keys after retarget build={ret_keys_b}; new live files={ret_live}. "
                f"The prune root follows the current (base / 'tests').resolve(), so the old external key is no longer under it.",
                outcome=None if ret_ok else "LIMIT")
            detail["PRUNE_SYMLINK_RETARGET"] = {"keys_a": ret_keys_a, "keys_b": ret_keys_b,
                                                "live_b": ret_live}

            # ================= TEST FILE HYGIENE =================
            test_path = TARGET / "naroth" / "tests" / "test_naroth_cli.py"
            old_test_text = git(["show", f"{PARENT_HEAD}:naroth/tests/test_naroth_cli.py"])
            new_test_text = test_path.read_text(encoding="utf-8")
            size = test_path.stat().st_size
            cap = 1024 * 1024
            old_funcs = function_dumps(ast.parse(old_test_text, filename="test_naroth_cli.py"))
            new_funcs = function_dumps(ast.parse(new_test_text, filename="test_naroth_cli.py"))
            missing = sorted(set(old_funcs) - set(new_funcs))
            added_funcs = sorted(set(new_funcs) - set(old_funcs))
            altered = sorted(k for k in old_funcs if k in new_funcs and old_funcs[k] != new_funcs[k])
            test_diff = git(["diff", f"{PARENT_HEAD}..{head}", "--", "naroth/tests/test_naroth_cli.py"])
            added_lines = [line for line in test_diff.splitlines()
                           if line.startswith("+") and not line.startswith("+++")]
            removed_lines = [line for line in test_diff.splitlines()
                             if line.startswith("-") and not line.startswith("---")]
            new_expected = None
            for node in ast.walk(ast.parse(new_test_text)):
                if (isinstance(node, ast.Assign) and len(node.targets) == 1
                        and isinstance(node.targets[0], ast.Name)
                        and node.targets[0].id == "EXPECTED_CLI_TEST_COUNT"
                        and isinstance(node.value, ast.Constant)):
                    new_expected = node.value.value
            f2_ok = (
                size < cap and not missing and not altered and not added_funcs
                and new_expected == 571 and len(old_funcs) == len(new_funcs)
                and "-EXPECTED_CLI_TEST_COUNT = 566" in removed_lines
                and "+EXPECTED_CLI_TEST_COUNT = 571" in added_lines
            )
            add("F2-TEST-FILE-SIZE-BODIES",
                "test_naroth_cli.py is under 1 MiB; no old test body changed; only EXPECTED_CLI_TEST_COUNT 566 -> 571",
                f2_ok,
                f"size={size} B cap={cap} B margin={cap - size} B; old/new funcs={len(old_funcs)}/{len(new_funcs)}; "
                f"missing={missing}; added={added_funcs}; altered={altered}; EXPECTED={new_expected}; "
                f"added/removed lines={len(added_lines)}/{len(removed_lines)}.")
            detail["F2"] = {"size": size, "margin": cap - size, "missing": missing,
                            "added": added_funcs, "altered": altered,
                            "new_expected": new_expected,
                            "added_lines": added_lines, "removed_lines": removed_lines}

            # Round 95 file change is only import + base; bodies unchanged.
            r95_old_text = git(["show", f"{PARENT_HEAD}:naroth/tests/cli_phase2_round95_tests.py"])
            r95_new_text = (TARGET / "naroth" / "tests" / "cli_phase2_round95_tests.py").read_text(encoding="utf-8")
            r95_old_funcs = function_dumps(ast.parse(r95_old_text))
            r95_new_funcs = function_dumps(ast.parse(r95_new_text))
            r95_missing = sorted(set(r95_old_funcs) - set(r95_new_funcs))
            r95_added = sorted(set(r95_new_funcs) - set(r95_old_funcs))
            r95_altered = sorted(k for k in r95_old_funcs
                                 if k in r95_new_funcs and r95_old_funcs[k] != r95_new_funcs[k])
            r95_diff = git(["diff", f"{PARENT_HEAD}..{head}", "--", "naroth/tests/cli_phase2_round95_tests.py"])
            r95_added_lines = [line for line in r95_diff.splitlines()
                               if line.startswith("+") and not line.startswith("+++")]
            r95_removed_lines = [line for line in r95_diff.splitlines()
                                 if line.startswith("-") and not line.startswith("---")]
            r94_same = git(["diff", f"{PARENT_HEAD}..{head}", "--",
                            "naroth/tests/cli_phase2_round94_tests.py"]) == ""
            r95_ok = (
                not r95_missing and not r95_added and not r95_altered
                and len(r95_added_lines) == 2 and len(r95_removed_lines) == 1
                and any("from tests.cli_phase2_round96_tests import R96Mixin" in line
                        for line in r95_added_lines)
                and any("class R95Mixin(R96Mixin):" in line for line in r95_added_lines)
                and any("class R95Mixin:" == line.lstrip("-").strip() for line in r95_removed_lines)
                and r94_same
            )
            add("F3-ROUND95-BODIES-UNCHANGED",
                "Round 95 test bodies are unchanged; only R96Mixin import and R95Mixin base changed; Round 94 file is byte-identical",
                r95_ok,
                f"missing={r95_missing}; added={r95_added}; altered={r95_altered}; "
                f"diff added={r95_added_lines}; diff removed={r95_removed_lines}; round94 same={r94_same}.")
            detail["F3"] = {"missing": r95_missing, "added": r95_added,
                            "altered": r95_altered,
                            "added_lines": r95_added_lines,
                            "removed_lines": r95_removed_lines,
                            "r94_same": r94_same}

            # R93/R92 byte-identical; round96 file has 5 tests, no skips.
            r93_same = git(["diff", f"{PARENT_HEAD}..{head}", "--",
                            "naroth/tests/cli_phase2_round93_tests.py"]) == ""
            r92_same = git(["diff", f"{PARENT_HEAD}..{head}", "--",
                            "naroth/tests/cli_phase2_round92_tests.py"]) == ""
            r96_text = (TARGET / "naroth" / "tests" / "cli_phase2_round96_tests.py").read_text(encoding="utf-8")
            r96_tree = ast.parse(r96_text)
            r96_funcs = function_dumps(r96_tree)
            r96_names = sorted(k.split(".", 1)[1] for k in r96_funcs
                               if k.startswith("R96Mixin.test_"))
            r96_helpers = sorted(k.split(".", 1)[1] for k in r96_funcs
                                 if k.startswith("R96Mixin._"))
            r96_skips = re.findall(r"@unittest\.skip\w*|@mock\.patch.*skip", r96_text)
            r96_file_ok = (
                len(r96_names) == 5 and all(n.startswith("test_round96_") for n in r96_names)
                and not r96_skips and r93_same and r92_same
            )
            add("F4-NEW-ROUND96-TESTS",
                "Round 96 test file has exactly 5 test_round96_* methods, no skips; Round 93 and 92 test files are byte-identical",
                r96_file_ok,
                f"R96Mixin tests={r96_names}; helpers={r96_helpers}; skips={r96_skips}; "
                f"round93 byte-identical={r93_same}; round92 byte-identical={r92_same}.")
            detail["F4"] = {"r96_tests": r96_names, "r96_helpers": r96_helpers, "skips": r96_skips,
                            "r93_same": r93_same, "r92_same": r92_same}

            # Loader counts and MRO on both heads.
            new_loader = inspect_loader(TARGET / "naroth", home)
            old_loader = inspect_loader(OLD_TARGET / "naroth", home)
            old_ids = set(old_loader.get("ids") or [])
            new_ids = set(new_loader.get("ids") or [])
            added_ids = sorted(new_ids - old_ids)
            removed_ids = sorted(old_ids - new_ids)
            expected_added = sorted(
                f"tests.test_naroth_cli.NarothCliTests.{name}"
                for name in (new_loader.get("r96_tests") or [])
            )
            loader_ok = (
                new_loader.get("count") == 571
                and new_loader.get("expected_count") == 571
                and old_loader.get("count") == 566
                and old_loader.get("expected_count") == 566
                and removed_ids == []
                and added_ids == expected_added
                and len(added_ids) == 5
                and "R96Mixin" in (new_loader.get("mro") or [])
                and new_loader.get("r95_bases") == ["R96Mixin"]
                and new_loader.get("r94_bases") == ["R95Mixin"]
                and new_loader.get("r93_bases") == ["R94Mixin"]
                and new_loader.get("r92_bases") == ["R93Mixin"]
            )
            add("F5-LOADER-AND-MRO",
                "Loader count is 571 on 5a0784cd (566 on 7038ea86) with exactly 5 added test_round96 IDs, none removed, R96Mixin in MRO",
                loader_ok,
                f"new count={new_loader.get('count')} expected={new_loader.get('expected_count')}; "
                f"old count={old_loader.get('count')} expected={old_loader.get('expected_count')}; "
                f"added={added_ids}; removed={removed_ids}; R95/R94/R93/R92 bases="
                f"{new_loader.get('r95_bases')}/{new_loader.get('r94_bases')}/{new_loader.get('r93_bases')}/{new_loader.get('r92_bases')}; "
                f"R96 in MRO={'R96Mixin' in (new_loader.get('mro') or [])}; loader errors="
                f"{new_loader.get('error')!r}/{old_loader.get('error')!r}.")
            detail["F5"] = {"new_count": new_loader.get("count"),
                            "new_expected": new_loader.get("expected_count"),
                            "old_count": old_loader.get("count"),
                            "old_expected": old_loader.get("expected_count"),
                            "added_ids": added_ids, "removed_ids": removed_ids,
                            "r95_bases": new_loader.get("r95_bases"),
                            "r94_bases": new_loader.get("r94_bases"),
                            "r93_bases": new_loader.get("r93_bases"),
                            "r92_bases": new_loader.get("r92_bases"),
                            "mro": new_loader.get("mro"),
                            "r95_tests": new_loader.get("r95_tests"),
                            "r96_tests": new_loader.get("r96_tests")}

            # Imports / network tokens / worktree final.
            product_files = [
                "naroth/naroth_cli/selfdev.py",
                "naroth/naroth_cli/symbol_graph.py",
            ]
            local_module_names = {
                p.stem for p in (TARGET / "naroth" / "naroth_cli").glob("*.py")
                if p.name != "__init__.py"
            }
            local_module_names.update(
                p.stem for p in (TARGET / "naroth").glob("*.py")
            )
            product_imports: dict[str, list[str]] = {}
            imports_ok = True
            for rel in product_files:
                tree = ast.parse((TARGET / rel).read_text(encoding="utf-8"))
                names = set()
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            names.add(alias.name.split(".", 1)[0])
                    elif isinstance(node, ast.ImportFrom):
                        if node.level == 0 and node.module:
                            names.add(node.module.split(".", 1)[0])
                names.discard("__future__")
                product_imports[rel] = sorted(names)
                for name in names:
                    if (name not in ALLOWED_STDLIB and name != "naroth_cli"
                            and name != "builtins" and name not in local_module_names):
                        imports_ok = False
            diff_text = git(["diff", f"{PARENT_HEAD}..{head}", "--", *product_files])
            added_text = "\n".join(line for line in diff_text.splitlines()
                                   if line.startswith("+") and not line.startswith("+++"))
            net_re = re.compile(r"\b(requests|urllib|httpx|socket|curl|ollama|openai|https?://)\b", re.I)
            secret_re = re.compile(r"(sk-[A-Za-z0-9]{10,}|AKIA[0-9A-Z]{12,}|BEGIN [A-Z ]*PRIVATE KEY|ghp_[A-Za-z0-9]{10,})")
            product_net_hits = sorted(set(net_re.findall(added_text)))
            secret_hits = sorted(set(secret_re.findall(added_text)))
            final_status = git(["status", "--porcelain"]).strip()
            add("H2-IMPORTS-NETWORK-CLEAN",
                "Changed product modules use only stdlib/local imports, added lines have no network/Ollama/secret tokens, and the worktree is still clean",
                imports_ok and not product_net_hits and not secret_hits and final_status == "",
                f"imports_ok={imports_ok}; product_imports={product_imports}; "
                f"product added-line network tokens={product_net_hits}; secret hits={secret_hits}; "
                f"worktree status={final_status!r}.")
            detail["H2"] = {"imports_ok": imports_ok, "product_imports": product_imports,
                            "product_net_hits": product_net_hits,
                            "secret_hits": secret_hits,
                            "status": final_status}
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home

    failed = [c["id"] for c in checks if not c["passed"] and c["outcome"] != "LIMIT"]
    limits = [c["id"] for c in checks if c["outcome"] == "LIMIT"]
    payload = {
        "checked_head": head,
        "expected_head": EXPECTED_HEAD,
        "parent_head": parent,
        "expected_parent": PARENT_HEAD,
        "passed": not failed,
        "failed": failed,
        "limits": limits,
        "counts": {
            "total": len(checks),
            "pass": sum(1 for c in checks if c["outcome"] == "PASS"),
            "fail": sum(1 for c in checks if c["outcome"] == "FAIL"),
            "limit": sum(1 for c in checks if c["outcome"] == "LIMIT"),
        },
        "checks": checks,
        "detail": detail,
    }
    (HERE / "round96_attacks.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("ALL_CHECKS_PASS", payload["passed"], "FAILED", failed, flush=True)
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
