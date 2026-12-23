#!/usr/bin/env python3
"""Round 94 attacks, real-run wiring checks and honesty checks for head f5d8113f.

Uses the R94 checkout at /tmp/naroth-cli-head-r94-24405f95 and small temp
fixtures.  Does not change product code.  Writes round94_attacks.json.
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
EXPECTED_HEAD = "f5d8113fcc18ce6e8432b11f835683e3c948976f"
PARENT_HEAD = "aa47d547ab7952e49610046f62f339124cf4871f"
OLD_TARGET = Path("/tmp/naroth-cli-head-r93-24405f95")
TARGET = Path("/tmp/naroth-cli-head-r94-24405f95")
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


def inspect_tests(naroth_dir: Path, home: Path) -> dict:
    code = (
        "import json, sys, unittest\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import tests.test_naroth_cli as main_mod\n"
        "mods = {}\n"
        "for name in ('cli_phase2_round92_tests', 'cli_phase2_round93_tests',\n"
        "             'cli_phase2_round94_tests'):\n"
        "    try:\n"
        "        mods[name] = __import__('tests.' + name, fromlist=['*'])\n"
        "    except Exception as exc:\n"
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
        "expected = None\n"
        "for node in main_mod.__dict__.values():\n"
        "    pass\n"
        "expected = getattr(main_mod, 'EXPECTED_CLI_TEST_COUNT', None)\n"
        "print(json.dumps({\n"
        "  'count': suite.countTestCases(),\n"
        "  'ids': ids,\n"
        "  'expected_count': expected,\n"
        "  'bases': [b.__name__ for b in main_mod.NarothCliTests.__bases__],\n"
        "  'mro': [c.__name__ for c in main_mod.NarothCliTests.__mro__],\n"
        "  'r92_bases': [b.__name__ for b in r92.R92Mixin.__bases__] if r92 else ['NO_R92'],\n"
        "  'r93_bases': [b.__name__ for b in r93.R93Mixin.__bases__] if r93 else ['NO_R93'],\n"
        "  'r94_bases': [b.__name__ for b in r94.R94Mixin.__bases__] if r94 else ['NO_R94'],\n"
        "  'r93_tests': sorted(n for n in vars(r93.R93Mixin) if n.startswith('test_')) if r93 else ['NO_R93'],\n"
        "  'r94_tests': sorted(n for n in vars(r94.R94Mixin) if n.startswith('test_')) if r94 else ['NO_R94'],\n"
        "  'r92_tests': sorted(n for n in vars(r92.R92Mixin) if n.startswith('test_')) if r92 else ['NO_R92'],\n"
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
    import naroth_cli  # noqa: E402
    from naroth_cli import (  # noqa: E402
        core, gap_discovery, native_planner, repo as repo_mod, runner, selfdev,
        skills, symbol_graph, theme,
    )
    from tests.cli_memory_fixtures import MISSING_IMAGE, NAROTH_DIR  # noqa: E402

    def cache_for(base: Path) -> list[tuple]:
        prefix = str(base.resolve())
        return sorted(key for key in symbol_graph._SCAN_CACHE
                      if key[0] == prefix or key[0].startswith(prefix + "/"))

    checks: list[dict] = []
    detail: dict = {
        "checked_head": head,
        "expected_head": EXPECTED_HEAD,
        "parent_head": parent,
        "expected_parent": PARENT_HEAD,
        "target": str(TARGET),
        "module_path": str(Path(naroth_cli.__file__).resolve()),
    }

    def add(cid: str, name: str, passed: bool, evidence: str,
            outcome: str | None = None) -> None:
        outcome = outcome or ("PASS" if passed else "FAIL")
        checks.append({"id": cid, "name": name, "passed": bool(passed),
                       "outcome": outcome, "evidence": evidence})
        print(cid, outcome, evidence[:500], flush=True)

    def make_repo(root: Path, name: str, calc: str, test: str) -> Path:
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

    real_parse = ast.parse
    parse_calls: list[str] = []

    def counting_parse(source, filename="<unknown>", mode="exec", *args, **kwargs):
        parse_calls.append(str(filename))
        return real_parse(source, filename=filename, mode=mode, *args, **kwargs)

    def counting_build(base: Path):
        parse_calls.clear()
        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            graph = symbol_graph.build(base)
        calls = list(parse_calls)
        parse_calls.clear()
        return graph, calls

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

    with tempfile.TemporaryDirectory(prefix="naroth-r94-attacks-") as temp_name:
        root = Path(temp_name)
        home = root / "home"
        home.mkdir()
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            # ================= CLAIM 1: CACHE KEY LOCAL MODULES =================
            alpha_src = "def one():\n    return 1\n\ndef two():\n    return 2\n"
            base_a1 = make_base(
                root, "a1-local-module",
                {"test_x.py": (
                    "import unittest\n"
                    "from naroth_cli import alpha, newmod\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_x(self):\n"
                    "        self.assertEqual(alpha.one(), 1)\n"
                    "        self.assertEqual(newmod.f(), 7)\n"
                )},
                {"alpha.py": alpha_src},
            )
            symbol_graph._SCAN_CACHE.clear()
            a1_before, a1_cold_calls = counting_build(base_a1)
            fresh_before = sorted(gap_discovery.called_functions(base_a1))
            (base_a1 / "naroth_cli" / "newmod.py").write_text(
                "def f():\n    return 7\n", encoding="utf-8")
            a1_after, a1_after_calls = counting_build(base_a1)
            fresh_after = sorted(gap_discovery.called_functions(base_a1))
            a1_warm, a1_warm_calls = counting_build(base_a1)
            a1_keys = cache_for(base_a1)
            module_key_a1 = tuple(sorted(gap_discovery._local_module_names(base_a1)))
            a1_ok = (
                a1_before.pairs == [("alpha", "one")]
                and fresh_before == [("alpha", "one")]
                and a1_cold_calls == ["test_x.py"]
                and a1_after.pairs == [("alpha", "one"), ("newmod", "f")]
                and fresh_after == [("alpha", "one"), ("newmod", "f")]
                and a1_after_calls == ["test_x.py"]
                and a1_after.who_calls("newmod", "f") == ["tests.test_x.T.test_x"]
                and a1_after.who_calls("alpha", "one") == ["tests.test_x.T.test_x"]
                and a1_warm.pairs == a1_after.pairs and a1_warm_calls == []
                and len(a1_keys) == 1 and a1_keys[0][3] == module_key_a1
                and "newmod" in a1_keys[0][3]
            )
            add("A1-NEW-LOCAL-MODULE-INVALIDATES",
                "Adding naroth_cli/newmod.py invalidates the warm entry once and the next build sees the new pair",
                a1_ok,
                f"before pairs={a1_before.pairs} fresh={fresh_before} cold_calls={a1_cold_calls}; "
                f"after add pairs={a1_after.pairs} fresh={fresh_after} calls={a1_after_calls}; "
                f"who_calls newmod.f={a1_after.who_calls('newmod', 'f')}; warm calls={a1_warm_calls}; "
                f"cache_for_base={len(a1_keys)} key_module_tuple={a1_keys[0][3] if a1_keys else None}.")
            detail["A1"] = {"before_pairs": a1_before.pairs, "after_pairs": a1_after.pairs,
                            "after_calls": a1_after_calls, "warm_calls": a1_warm_calls,
                            "cache_entries": len(a1_keys), "module_key": list(module_key_a1)}
            a1_keys_mismatch = [list(k) for k in a1_keys if len(k) != 4 or k[3] != module_key_a1]
            add("A5-CACHE-KEY-SHAPE",
                "Every cache key for the fixture is (resolved path, mtime_ns, size, sorted local module tuple)",
                not a1_keys_mismatch and all(len(k) == 4 for k in a1_keys),
                f"keys={[(k[0].rsplit('/', 1)[-1], k[1], k[2], k[3]) for k in a1_keys]}; "
                f"expected_module_tuple={module_key_a1}; mismatches={a1_keys_mismatch}.")

            # A2: unrelated edit (README and a non-module-list source body change).
            alpha_path = base_a1 / "naroth_cli" / "alpha.py"
            alpha_before_stat = alpha_path.stat()
            (base_a1 / "README.md").write_text("notes\n", encoding="utf-8")
            (base_a1 / "README.md").write_text("notes changed\n", encoding="utf-8")
            alpha_path.write_text(alpha_src.replace("return 1", "return 5"), encoding="utf-8")
            alpha_after_stat = alpha_path.stat()
            a2_graph, a2_calls = counting_build(base_a1)
            a2_ok = (
                a2_calls == []
                and a2_graph.pairs == a1_warm.pairs
                and a2_graph.who_calls("alpha", "one") == ["tests.test_x.T.test_x"]
                and (alpha_before_stat.st_mtime_ns != alpha_after_stat.st_mtime_ns
                     or alpha_before_stat.st_size != alpha_after_stat.st_size)
            )
            add("A2-UNRELATED-EDIT-STAYS-WARM",
                "Editing README.md and the body of an existing local module does not invalidate the test scan cache",
                a2_ok,
                f"alpha mtime_ns {alpha_before_stat.st_mtime_ns}->{alpha_after_stat.st_mtime_ns}; "
                f"README edited; build calls={a2_calls}; pairs={a2_graph.pairs} "
                f"(same as warm={a1_warm.pairs}); who_calls alpha.one={a2_graph.who_calls('alpha', 'one')}.")
            detail["A2"] = {"calls": a2_calls, "pairs": a2_graph.pairs}

            # A3: local module rename and delete both change the module set and invalidate.
            base_a3 = make_base(
                root, "a3-module-rename-delete",
                {"test_x.py": (
                    "import unittest\n"
                    "from naroth_cli import alpha, beta\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_x(self):\n"
                    "        self.assertEqual(alpha.one(), 1)\n"
                    "        self.assertEqual(beta.f(), 1)\n"
                )},
                {"alpha.py": alpha_src, "beta.py": "def f():\n    return 1\n"},
            )
            a3_cold, a3_cold_calls = counting_build(base_a3)
            (base_a3 / "naroth_cli" / "beta.py").rename(base_a3 / "naroth_cli" / "gamma.py")
            a3_renamed, a3_renamed_calls = counting_build(base_a3)
            fresh_renamed = sorted(gap_discovery.called_functions(base_a3))
            (base_a3 / "naroth_cli" / "gamma.py").unlink()
            a3_deleted, a3_deleted_calls = counting_build(base_a3)
            fresh_deleted = sorted(gap_discovery.called_functions(base_a3))
            a3_keys = cache_for(base_a3)
            a3_ok = (
                a3_cold.pairs == [("alpha", "one"), ("beta", "f")]
                and a3_renamed.pairs == [("alpha", "one")]
                and a3_renamed_calls == ["test_x.py"]
                and fresh_renamed == a3_renamed.pairs
                and a3_deleted.pairs == [("alpha", "one")]
                and a3_deleted_calls == ["test_x.py"]
                and fresh_deleted == a3_deleted.pairs
                and len(a3_keys) == 1
            )
            add("A3-LOCAL-MODULE-RENAME-DELETE-INVALIDATES",
                "Renaming or deleting a local module changes the key, re-scans once, and matches the fresh probe",
                a3_ok,
                f"cold pairs={a3_cold.pairs} calls={a3_cold_calls}; after rename pairs={a3_renamed.pairs} "
                f"calls={a3_renamed_calls} fresh={fresh_renamed}; after delete pairs={a3_deleted.pairs} "
                f"calls={a3_deleted_calls} fresh={fresh_deleted}; cache_for_base={len(a3_keys)}.")
            detail["A3"] = {"cold_pairs": a3_cold.pairs, "renamed_pairs": a3_renamed.pairs,
                            "deleted_pairs": a3_deleted.pairs, "cache_entries": len(a3_keys)}

            # A4: same-size edit of one of two test files parses only that file and prunes its old key.
            base_a4 = make_base(
                root, "a4-one-file-edit",
                {"test_a.py": (
                    "import unittest\nfrom naroth_cli import alpha\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_one(self):\n"
                    "        self.assertEqual(alpha.one(), 1)\n"
                ),
                 "test_b.py": (
                    "import unittest\nfrom naroth_cli import alpha\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_two(self):\n"
                    "        self.assertEqual(alpha.two(), 2)\n"
                 )},
                {"alpha.py": alpha_src},
            )
            a4_cold, a4_cold_calls = counting_build(base_a4)
            test_b = base_a4 / "tests" / "test_b.py"
            old_b = test_b.read_text(encoding="utf-8")
            new_b = old_b.replace("alpha.two(), 2", "alpha.one(), 1")
            assert len(new_b.encode()) == len(old_b.encode())
            test_b.write_text(new_b, encoding="utf-8")
            a4_new, a4_new_calls = counting_build(base_a4)
            fresh_a4 = sorted(gap_discovery.called_functions(base_a4))
            a4_keys = cache_for(base_a4)
            a4_ok = (
                sorted(a4_cold_calls) == ["test_a.py", "test_b.py"]
                and a4_cold.pairs == [("alpha", "one"), ("alpha", "two")]
                and a4_new_calls == ["test_b.py"]
                and a4_new.pairs == [("alpha", "one")]
                and fresh_a4 == [("alpha", "one")]
                and len(a4_keys) == 2
                and len({k[0] for k in a4_keys}) == 2
            )
            add("A4-ONE-FILE-EDIT-PRUNES-OLD-KEY",
                "A same-size edit of test_b.py parses only test_b.py, prunes its old key, and updates pairs",
                a4_ok,
                f"cold calls={a4_cold_calls} pairs={a4_cold.pairs}; edit calls={a4_new_calls} "
                f"pairs={a4_new.pairs} fresh={fresh_a4}; cache_for_base={len(a4_keys)} "
                f"distinct_paths={len({k[0] for k in a4_keys})}.")
            detail["A4"] = {"cold_calls": a4_cold_calls, "edit_calls": a4_new_calls,
                            "pairs": a4_new.pairs, "cache_entries": len(a4_keys)}

            # ================= CLAIM 2: CAP GONE, 300 / 2000 FILES, GROWTH =================
            def big_fixture(name: str, count: int) -> Path:
                base = root / name / "naroth"
                (base / "naroth_cli").mkdir(parents=True)
                (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
                (base / "naroth_cli" / "alpha.py").write_text(alpha_src, encoding="utf-8")
                (base / "tests").mkdir()
                (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
                source = (
                    "import unittest\nfrom naroth_cli import alpha\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_one(self):\n"
                    "        self.assertEqual(alpha.one(), 1)\n"
                )
                for number in range(count):
                    (base / "tests" / f"test_m{number:04d}.py").write_text(
                        source, encoding="utf-8")
                return base

            base_300 = big_fixture("b1-300-files", 300)
            symbol_graph._SCAN_CACHE.clear()
            t0 = time.perf_counter()
            b1_cold, b1_cold_calls = counting_build(base_300)
            b1_cold_seconds = time.perf_counter() - t0
            b1_keys_cold = cache_for(base_300)
            t0 = time.perf_counter()
            b1_warm, b1_warm_calls = counting_build(base_300)
            b1_warm_seconds = time.perf_counter() - t0
            b1_keys_warm = cache_for(base_300)
            fresh_300 = sorted(gap_discovery.called_functions(base_300))
            b1_ok = (
                len(b1_cold_calls) == 300
                and len(b1_keys_cold) == 300
                and b1_warm_calls == []
                and len(b1_keys_warm) == 300
                and b1_cold.pairs == [("alpha", "one")]
                and b1_warm.pairs == b1_cold.pairs == fresh_300
                and b1_cold.edges() == b1_warm.edges()
            )
            add("B1-300-FILES-WARM-ZERO-PARSE",
                "A 300-test-file tree parses 300 files cold, holds 300 entries, and parses 0 on the unchanged warm build",
                b1_ok,
                f"cold parse calls={len(b1_cold_calls)} in {b1_cold_seconds:.3f}s; cold cache entries={len(b1_keys_cold)}; "
                f"warm parse calls={len(b1_warm_calls)} in {b1_warm_seconds:.3f}s; warm cache entries={len(b1_keys_warm)}; "
                f"pairs={b1_warm.pairs} fresh={fresh_300}; edges count={len(b1_warm.edges())}.")
            detail["B1"] = {"cold_calls": len(b1_cold_calls), "warm_calls": len(b1_warm_calls),
                            "cold_cache": len(b1_keys_cold), "warm_cache": len(b1_keys_warm),
                            "cold_seconds": round(b1_cold_seconds, 3),
                            "warm_seconds": round(b1_warm_seconds, 3)}

            base_2000 = big_fixture("b2-2000-files", 2000)
            symbol_graph._SCAN_CACHE.clear()
            t0 = time.perf_counter()
            b2_cold, b2_cold_calls = counting_build(base_2000)
            b2_cold_seconds = time.perf_counter() - t0
            b2_keys_cold = cache_for(base_2000)
            t0 = time.perf_counter()
            b2_warm, b2_warm_calls = counting_build(base_2000)
            b2_warm_seconds = time.perf_counter() - t0
            b2_keys_warm = cache_for(base_2000)
            b2_ok = (
                len(b2_cold_calls) == 2000
                and len(b2_keys_cold) == 2000
                and b2_warm_calls == []
                and len(b2_keys_warm) == 2000
                and b2_cold.pairs == [("alpha", "one")]
                and b2_warm.pairs == b2_cold.pairs
                and b2_cold.edges() == b2_warm.edges()
            )
            add("B2-2000-FILES-WARM-ZERO-PARSE",
                "A 2,000-test-file tree parses 2,000 files cold, holds 2,000 entries, and parses 0 on the unchanged warm build",
                b2_ok,
                f"cold parse calls={len(b2_cold_calls)} in {b2_cold_seconds:.3f}s; cold cache entries={len(b2_keys_cold)}; "
                f"warm parse calls={len(b2_warm_calls)} in {b2_warm_seconds:.3f}s; warm cache entries={len(b2_keys_warm)}; "
                f"pairs={b2_warm.pairs} edges count={len(b2_warm.edges())}.")
            detail["B2"] = {"cold_calls": len(b2_cold_calls), "warm_calls": len(b2_warm_calls),
                            "cold_cache": len(b2_keys_cold), "warm_cache": len(b2_keys_warm),
                            "cold_seconds": round(b2_cold_seconds, 3),
                            "warm_seconds": round(b2_warm_seconds, 3)}

            # B3: bounded cache per path on edits and a module-set change in a static tree.
            symbol_graph._SCAN_CACHE.clear()
            _, b3_cold_calls = counting_build(base_300)
            edit_calls = []
            edited_file = base_300 / "tests" / "test_m0000.py"
            base_text = edited_file.read_text(encoding="utf-8")
            for index in range(5):
                edited_file.write_text(base_text + ("\n# edit %d\n" % index), encoding="utf-8")
                _, calls = counting_build(base_300)
                edit_calls.append(calls)
            keys_after_edits = cache_for(base_300)
            (base_300 / "naroth_cli" / "newmod.py").write_text(
                "def f():\n    return 7\n", encoding="utf-8")
            b3_module, b3_module_calls = counting_build(base_300)
            keys_after_module = cache_for(base_300)
            new_module_key = tuple(sorted(gap_discovery._local_module_names(base_300)))
            b3_ok = (
                len(b3_cold_calls) == 300
                and all(calls == ["test_m0000.py"] for calls in edit_calls)
                and len(keys_after_edits) == 300
                and len(b3_module_calls) == 300
                and len(keys_after_module) == 300
                and all(k[3] == new_module_key for k in keys_after_module)
            )
            add("B3-STATIC-REPO-CACHE-STAYS-BOUNDED",
                "Repeated edits of one test file keep 300 entries; adding a module re-keys once and still leaves 300 entries",
                b3_ok,
                f"fresh cold calls={len(b3_cold_calls)}; edit calls={edit_calls}; cache entries after 5 edits={len(keys_after_edits)}; "
                f"module-add parse calls={len(b3_module_calls)}; cache entries after module add={len(keys_after_module)}; "
                f"all keys carry new module tuple={all(k[3] == new_module_key for k in keys_after_module)}; "
                f"pairs={b3_module.pairs}.")
            detail["B3"] = {"edit_calls": edit_calls, "cache_after_edits": len(keys_after_edits),
                            "module_add_calls": len(b3_module_calls),
                            "cache_after_module": len(keys_after_module)}

            # B4: delete and rename: old resolved-path entries are never pruned.
            base_b4 = make_base(
                root, "b4-delete-rename-leak",
                {"test_a.py": (
                    "import unittest\nfrom naroth_cli import alpha\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_one(self):\n"
                    "        self.assertEqual(alpha.one(), 1)\n"
                )},
                {"alpha.py": alpha_src},
            )
            symbol_graph._SCAN_CACHE.clear()
            b4_cold, _ = counting_build(base_b4)
            keys_cold = cache_for(base_b4)
            test_file = base_b4 / "tests" / "test_a.py"
            test_file.rename(base_b4 / "tests" / "test_b.py")
            b4_renamed, b4_rename_calls = counting_build(base_b4)
            keys_renamed = cache_for(base_b4)
            (base_b4 / "tests" / "test_b.py").unlink()
            b4_deleted, b4_delete_calls = counting_build(base_b4)
            keys_deleted = cache_for(base_b4)
            names_deleted = sorted(Path(k[0]).name for k in keys_deleted)
            # 20 rename cycles on a tree that always has one test file.
            current = "test_r000.py"
            (base_b4 / "tests" / current).write_text(
                "import unittest\nfrom naroth_cli import alpha\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_one(self):\n"
                "        self.assertEqual(alpha.one(), 1)\n",
                encoding="utf-8",
            )
            cycle_entries = []
            for number in range(20):
                nxt = f"test_r{number + 1:03d}.py"
                (base_b4 / "tests" / current).rename(base_b4 / "tests" / nxt)
                current = nxt
                counting_build(base_b4)
                cycle_entries.append(len(cache_for(base_b4)))
            live_files = [p.name for p in (base_b4 / "tests").glob("test_*.py")]
            leak = (
                len(keys_cold) == 1
                and len(keys_renamed) == 2
                and len(keys_deleted) == 2
                and len(cycle_entries) == 20
                and cycle_entries[-1] >= 22
                and len(live_files) == 1
            )
            add("B4-DELETE-RENAME-LEAK",
                "Deleted and renamed test paths leave old cache entries; cache grows without bound with path churn",
                not leak,
                f"cold cache={len(keys_cold)}; after rename cache={len(keys_renamed)}; after delete cache={len(keys_deleted)} "
                f"with live test files=0 and stale names={names_deleted}; 20 rename cycles with 1 live file leave "
                f"cache entries after each cycle={cycle_entries}; live files at end={live_files}; "
                f"builds after delete rename cycles: pairs after delete={b4_deleted.pairs} calls={b4_delete_calls}, "
                f"pairs after rename={b4_renamed.pairs} calls={b4_rename_calls}. "
                f"Old entries are pruned only for the same resolved path on insert (symbol_graph.py:223-225), "
                f"so delete/rename entries stay forever now that the cap is gone (symbol_graph.py:207-232).",
                outcome="FAIL" if leak else "PASS")
            detail["B4"] = {"cold_cache": len(keys_cold), "renamed_cache": len(keys_renamed),
                            "deleted_cache": len(keys_deleted), "stale_names": names_deleted,
                            "cycle_entries": cycle_entries, "live_files": live_files}

            # B5: default build edges vs fresh probe call sites (nested, lambda, reference, string).
            edge_test = (
                "import unittest\nfrom naroth_cli import alpha\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_plain(self):\n"
                "        self.assertEqual(alpha.one(), 1)\n"
                "    def test_nested(self):\n"
                "        def inner():\n"
                "            return alpha.one()\n"
                "        self.assertEqual(inner(), 1)\n"
                "    def test_lambda(self):\n"
                "        fn = lambda: alpha.one()\n"
                "        self.assertEqual(fn(), 1)\n"
                "    def test_ref(self):\n"
                "        fn = alpha.one\n"
                "        self.assertEqual(fn(), 1)\n"
                "    def test_string(self):\n"
                "        snippet = 'from naroth_cli import alpha\\nalpha.one()'\n"
                "        self.assertEqual(len(snippet), 40)\n"
            )
            base_b5 = make_base(root, "b5-edges", {"test_a.py": edge_test}, {"alpha.py": alpha_src})
            symbol_graph._SCAN_CACHE.clear()
            b5_graph = symbol_graph.build(base_b5)
            fresh_pairs_b5, fresh_edges_b5 = expected_graph(base_b5)
            probe_callers = sorted({site["test_id"] for site in gap_discovery.test_call_sites(base_b5)
                                    if site.get("module") == "alpha" and site.get("name") == "one"})
            graph_callers = b5_graph.who_calls("alpha", "one")
            edges_ok = b5_graph.edges() == fresh_edges_b5 and graph_callers == probe_callers
            r93_edges = None
            if (OLD_TARGET / "naroth" / "naroth_cli" / "symbol_graph.py").is_file():
                r93_code = (
                    "import json, sys\n"
                    "sys.path.insert(0, sys.argv[1])\n"
                    "from naroth_cli import symbol_graph\n"
                    "g = symbol_graph.build(sys.argv[2])\n"
                    "print(json.dumps({'edges': g.edges(), 'callers': g.who_calls('alpha', 'one')}))\n"
                )
                proc = subprocess.run(
                    [sys.executable, "-B", "-c", r93_code,
                     str(OLD_TARGET / "naroth"), str(base_b5)],
                    capture_output=True, text=True, timeout=60, check=False,
                    env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                )
                if proc.returncode == 0:
                    r93_edges = json.loads(proc.stdout)
            add("B5-DEFAULT-BUILD-EDGES-MATCH-PROBE-DATA",
                "Default build who_calls and edges match fresh test_call_sites probe data for direct, nested, lambda, reference and string callers",
                edges_ok,
                f"graph edges={b5_graph.edges()}; probe edges={fresh_edges_b5}; graph callers={graph_callers}; "
                f"probe callers={probe_callers}; R93 same fixture={r93_edges}. "
                f"R94 symbol_graph.py:226 does 'strict, _full = cached' and :231 'sites.extend(strict)', "
                f"so the full call sites are computed at :176-182 but discarded; the docstring at :13-17 still "
                f"claims the cache stores 'full call sites with nested scopes, references and embedded Python strings'.",
                outcome="FAIL" if not edges_ok else "PASS")
            detail["B5"] = {"graph_edges": b5_graph.edges(), "probe_edges": fresh_edges_b5,
                            "graph_callers": graph_callers, "probe_callers": probe_callers,
                            "r93": r93_edges}

            # ================= CLAIM 3: TEST-NAME RULE =================
            tester_names = ("tester.py", "testimonial.py", "testing_utils.py",
                            "testament.py", "pkg/tester.py")
            tester_results = {}
            tester_bad = []
            for name in tester_names:
                library = skills.SkillLibrary()
                sfr = skills.skills_for_report({"changed_files": [name], "status": "passed_unverified"})
                rec = library.record({"changed_files": [name], "status": "passed_unverified"})
                item = {
                    "is_test_file": skills.is_test_file(name),
                    "changed_source_files": skills.changed_source_files({"changed_files": [name]}),
                    "skills_for_report": [s["id"] for s in sfr],
                    "language": sfr[0]["language"] if len(sfr) == 1 else None,
                    "library_record": [s["id"] for s in rec],
                    "library_skills": [s["id"] for s in library.skills],
                }
                tester_results[name] = item
                if (item["is_test_file"] or item["changed_source_files"] != [name]
                        or item["skills_for_report"] != ["source-change:" + name]
                        or item["language"] != ("typescript" if name.endswith(".ts") else "python")
                        or item["library_record"] != ["source-change:" + name]
                        or item["library_skills"] != ["source-change:" + name]):
                    tester_bad.append(name)
            add("D1-TESTER-LIKE-NAMES-RECORD-SKILL",
                "tester.py, testimonial.py, testing_utils.py and testament.py (plus pkg/tester.py) each record one source-change skill",
                not tester_bad,
                f"bad={tester_bad}; results={tester_results}.")
            detail["D1"] = {"results": tester_results, "bad": tester_bad}

            named_tests = ["test.py", "tests.py", "pkg/tests.py", "foo_tests.py",
                           "TestFoo.py", "pkg/testing.py", "pkg/testdata/x.py"]
            old_forms = [
                "tests/test_x.py", "test_calc.py", "pkg/tests/helper.py",
                "src/component.test.js", "spec/thing.spec.ts", "web/app_test.py",
                "conftest.py", "tests/__init__.py", "foo_test.py", "src/foo_spec.py",
                "test/x.py", "spec/x.py", "__tests__/x.js", "specs/x.py",
                "testing/x.py", "testdata/x.py", "test_data/x.py",
            ]
            all_old_test_paths = named_tests + [p for p in old_forms if p not in named_tests]
            old_test_results = {}
            old_test_bad = []
            for path in all_old_test_paths:
                library = skills.SkillLibrary()
                rec = library.record({"changed_files": [path], "status": "passed_unverified"})
                item = {
                    "is_test_file": skills.is_test_file(path),
                    "changed_source_files": skills.changed_source_files({"changed_files": [path]}),
                    "skills_for_report": [s["id"] for s in skills.skills_for_report({"changed_files": [path]})],
                    "skill_names": skills.skill_names_for_report({"changed_files": [path]}),
                    "library_record": rec,
                    "library_skills": list(library.skills),
                }
                old_test_results[path] = item
                if (not item["is_test_file"] or item["changed_source_files"]
                        or item["skills_for_report"] or item["skill_names"]
                        or item["library_record"] or item["library_skills"]):
                    old_test_bad.append(path)
            add("D2-ROUND93-TEST-PATHS-STILL-REJECTED",
                "All 7 named Round 93 test paths and all old test forms are still rejected in every skill API",
                not old_test_bad,
                f"tested={len(all_old_test_paths)}; failures={old_test_bad}; results={old_test_results}.")
            detail["D2"] = {"tested": all_old_test_paths, "failures": old_test_bad}

            own_shapes = [
                "conftest.py", "test_helpers.py", "tests_common.py",
                "spec/foo_spec.rb", "foo_spec.rb", "testdata/x.py",
                "pkg/testdata/x.py", "testdata/helper.js", "test",
                "src/test",
            ]
            own_results = {}
            for path in own_shapes:
                library = skills.SkillLibrary()
                rec = library.record({"changed_files": [path], "status": "passed_unverified"})
                own_results[path] = {
                    "is_test_file": skills.is_test_file(path),
                    "is_source": skills._is_source_file(path),
                    "changed_source_files": skills.changed_source_files({"changed_files": [path]}),
                    "skills_for_report": [s["id"] for s in skills.skills_for_report({"changed_files": [path]})],
                    "library_record": [s["id"] for s in rec],
                    "library_count": len(library.skills),
                }
            required_ok = (
                own_results["conftest.py"]["is_test_file"] is True
                and own_results["test_helpers.py"]["is_test_file"] is True
                and own_results["spec/foo_spec.rb"]["is_test_file"] is True
                and own_results["foo_spec.rb"]["is_test_file"] is True
                and own_results["testdata/x.py"]["is_test_file"] is True
                and own_results["pkg/testdata/x.py"]["is_test_file"] is True
                and own_results["testdata/helper.js"]["is_test_file"] is True
                and not own_results["test"]["skills_for_report"]
                and not own_results["src/test"]["skills_for_report"]
                and not own_results["conftest.py"]["skills_for_report"]
                and not own_results["test_helpers.py"]["skills_for_report"]
                and not own_results["spec/foo_spec.rb"]["skills_for_report"]
                and not own_results["testdata/x.py"]["skills_for_report"]
            )
            add("D3-OWN-SHAPES",
                "conftest.py, test_helpers.py, spec/*_spec.rb and testdata directories are rejected; extensionless 'test' records no skill",
                required_ok,
                f"required_ok={required_ok}; results={own_results}. "
                f"Note: tests_common.py is not classified as a test file and records source-change:tests_common.py; "
                f"extensionless 'test' has is_test_file=False but is not a source suffix so records no skill.",
                outcome="PASS" if required_ok else "FAIL")
            detail["D3"] = {"results": own_results, "required_ok": required_ok}

            source_paths = {"calc.py": "python", "pkg/calc.py": "python",
                            "app.js": "javascript", "src/util.ts": "typescript"}
            source_results = {}
            source_bad = []
            for path, language in source_paths.items():
                library = skills.SkillLibrary()
                sfr = skills.skills_for_report({"changed_files": [path], "status": "passed_unverified"})
                rec = library.record({"changed_files": [path], "status": "passed_unverified"})
                source_results[path] = {
                    "is_test_file": skills.is_test_file(path),
                    "changed_source_files": skills.changed_source_files({"changed_files": [path]}),
                    "skills_for_report": [s["id"] for s in sfr],
                    "language": sfr[0]["language"] if len(sfr) == 1 else None,
                    "library_record": [s["id"] for s in rec],
                    "library_count": len(library.skills),
                }
                if (source_results[path]["is_test_file"]
                        or source_results[path]["changed_source_files"] != [path]
                        or source_results[path]["skills_for_report"] != ["source-change:" + path]
                        or source_results[path]["language"] != language
                        or source_results[path]["library_record"] != ["source-change:" + path]
                        or source_results[path]["library_count"] != 1):
                    source_bad.append(path)
            mixed = {"changed_files": list(source_paths) + named_tests + ["README.md", "package.json", "tester.py"],
                     "status": "passed_unverified"}
            mixed_skills = [s["id"] for s in skills.skills_for_report(mixed)]
            mixed_ok = mixed_skills == [
                "source-change:app.js", "source-change:calc.py",
                "source-change:pkg/calc.py", "source-change:src/util.ts",
                "source-change:tester.py",
            ]
            add("D4-SOURCE-PATHS-MIXED",
                "calc.py, pkg/calc.py, app.js and src/util.ts each record one skill; a mixed report keeps only real sources",
                not source_bad and mixed_ok,
                f"bad={source_bad}; results={source_results}; mixed={mixed_skills}.")
            detail["D4"] = {"results": source_results, "mixed": mixed_skills}

            # D5: rename, move and delete through core._changed_files.
            def init_skill_repo(name: str) -> Path:
                repo = root / name
                repo.mkdir()
                for rel, text in {
                    "pkg/old.py": "def f():\n    return 1\n",
                    "tests/test_x.py": "import unittest\n",
                    "README.md": "x\n",
                }.items():
                    path = repo / rel
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(text, encoding="utf-8")
                repo_mod.git(repo, "init")
                repo_mod.git(repo, "add", ".")
                repo_mod.git(repo, "-c", "user.name=Test",
                             "-c", "user.email=test@example.invalid",
                             "commit", "-m", "initial fixture")
                return repo

            def tree_of(repo: Path) -> str:
                return repo_mod.git(repo, "write-tree").decode().strip()

            def skill_ids(changed):
                return [item["id"] for item in skills.skills_for_report({"changed_files": changed})]

            rename_repo = init_skill_repo("d5-rename")
            old_tree = tree_of(rename_repo)
            (rename_repo / "pkg" / "old.py").rename(rename_repo / "pkg" / "new.py")
            repo_mod.git(rename_repo, "add", "-A")
            rename_changed = core._changed_files(rename_repo, old_tree, tree_of(rename_repo))
            move_repo = init_skill_repo("d5-move")
            old_tree = tree_of(move_repo)
            (move_repo / "src").mkdir()
            (move_repo / "pkg" / "old.py").rename(move_repo / "src" / "moved.py")
            repo_mod.git(move_repo, "add", "-A")
            move_changed = core._changed_files(move_repo, old_tree, tree_of(move_repo))
            delete_repo = init_skill_repo("d5-delete")
            old_tree = tree_of(delete_repo)
            (delete_repo / "pkg" / "old.py").unlink()
            repo_mod.git(delete_repo, "add", "-A")
            delete_changed = core._changed_files(delete_repo, old_tree, tree_of(delete_repo))
            test_repo = init_skill_repo("d5-test-only")
            old_tree = tree_of(test_repo)
            (test_repo / "tests" / "test_x.py").write_text("import unittest\n# changed\n", encoding="utf-8")
            repo_mod.git(test_repo, "add", "-A")
            test_changed = core._changed_files(test_repo, old_tree, tree_of(test_repo))
            d5_results = {
                "rename": {"changed": rename_changed, "skills": skill_ids(rename_changed)},
                "move": {"changed": move_changed, "skills": skill_ids(move_changed)},
                "delete": {"changed": delete_changed, "skills": skill_ids(delete_changed)},
                "test_only": {"changed": test_changed, "skills": skill_ids(test_changed)},
            }
            d5_ok = (
                rename_changed == ["pkg/new.py", "pkg/old.py"]
                and skill_ids(rename_changed) == ["source-change:pkg/new.py", "source-change:pkg/old.py"]
                and move_changed == ["pkg/old.py", "src/moved.py"]
                and skill_ids(move_changed) == ["source-change:pkg/old.py", "source-change:src/moved.py"]
                and delete_changed == ["pkg/old.py"]
                and skill_ids(delete_changed) == ["source-change:pkg/old.py"]
                and test_changed == ["tests/test_x.py"]
                and skill_ids(test_changed) == []
            )
            add("D5-RENAME-MOVE-DELETE",
                "Rename, move, delete and test-only changes through core._changed_files keep the Round 93 skill results",
                d5_ok, f"results={d5_results}.")
            detail["D5"] = d5_results

            # ================= CLAIM 4: REAL SELF-DEVELOP RUN =================
            def theme_copy(name: str = "e1-selfdev-theme") -> Path:
                copy = root / name
                base = copy / "naroth"
                (base / "naroth_cli").mkdir(parents=True)
                shutil.copytree(
                    NAROTH_DIR / "naroth_cli", base / "naroth_cli",
                    dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__"),
                )
                (base / "tests").mkdir()
                (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
                (base / "tests" / "test_naroth_cli.py").write_text(
                    "import unittest\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_small(self):\n"
                    "        self.assertTrue(True)\n",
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
                    repo_path.read_text(encoding="utf-8").replace(
                        edits[0]["old"], edits[0]["new"], 1),
                    encoding="utf-8",
                )
                fg_old = (
                    "def _fg(rgb, bright=False):\n"
                    "    prefix = \"\\x1b[1m\" if bright else \"\"\n"
                    "    return prefix + f\"\\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m\"\n"
                )
                theme_path = base / "naroth_cli" / "theme.py"
                theme_text = theme_path.read_text(encoding="utf-8")
                if fg_old not in theme_text:
                    raise RuntimeError("theme fixture text missing")
                theme_path.write_text(
                    theme_text.replace(fg_old, fg_old.replace("return prefix + f", "return prefix - f"), 1),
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
                             "commit", "-m", "round 94 self-development copy")
                return copy

            def run_profile(fn):
                events: list[dict] = []
                codes = {
                    symbol_graph.build.__code__: "symbol_graph.build",
                    symbol_graph.gap_data.__code__: "symbol_graph.gap_data",
                    symbol_graph.SymbolGraph.who_calls.__code__: "SymbolGraph.who_calls",
                    symbol_graph.who_calls.__code__: "symbol_graph.who_calls",
                    symbol_graph._scan_test_file.__code__: "symbol_graph._scan_test_file",
                    gap_discovery.called_functions.__code__: "gap_discovery.called_functions",
                    gap_discovery.test_call_sites.__code__: "gap_discovery.test_call_sites",
                    selfdev._inspect_code.__code__: "selfdev._inspect_code",
                    selfdev._gap_with_callers.__code__: "selfdev._gap_with_callers",
                    selfdev._call_count_gate.__code__: "selfdev._call_count_gate",
                    selfdev._attempt_known_gap.__code__: "selfdev._attempt_known_gap",
                    selfdev._record_run_skills.__code__: "selfdev._record_run_skills",
                    gap_discovery._run_unittest_targets.__code__: "gap_discovery._run_unittest_targets",
                    gap_discovery._run_unittest_count.__code__: "gap_discovery._run_unittest_count",
                    ast.parse.__code__: "ast.parse",
                }

                def prof(frame, event, arg):
                    if event != "return":
                        return
                    name = codes.get(frame.f_code)
                    if name is None:
                        return
                    loc = frame.f_locals
                    back = frame.f_back
                    caller = back.f_code.co_name if back is not None else ""
                    item = {"fn": name, "caller": caller}
                    if name == "ast.parse":
                        item["filename"] = str(loc.get("filename", "<unknown>"))
                        item["caller_file"] = Path(back.f_code.co_filename).name if back else ""
                    elif name == "symbol_graph.build":
                        cp = loc.get("called_pairs")
                        cs = loc.get("call_sites")
                        item.update({
                            "called_pairs_none": cp is None,
                            "call_sites_none": cs is None,
                            "called_pairs_len": None if cp is None else len(cp),
                            "call_sites_len": None if cs is None else len(cs),
                            "pairs": list(arg.pairs) if arg is not None and hasattr(arg, "pairs") else None,
                        })
                    elif name == "symbol_graph.gap_data":
                        pt = loc.get("parsed_test")
                        item.update({
                            "parsed_test_none": pt is None,
                            "parsed_path": str(pt[0]) if pt else None,
                            "pairs_len": len(arg[0]) if arg else None,
                            "sites_len": len(arg[1]) if arg else None,
                        })
                    elif name == "symbol_graph._scan_test_file":
                        item.update({
                            "path": str(loc.get("path")),
                            "parsed_tree": loc.get("parsed_tree") is not None,
                            "parsed_text": isinstance(loc.get("parsed_text"), str),
                        })
                    elif name == "SymbolGraph.who_calls":
                        item.update({
                            "module": loc.get("module"),
                            "function": loc.get("function"),
                            "ret": list(arg) if isinstance(arg, (list, tuple)) else arg,
                        })
                    elif name in ("signal",):
                        pass
                    elif name == "selfdev._call_count_gate":
                        item["ret"] = list(arg) if isinstance(arg, tuple) else repr(arg)
                    else:
                        item["ret"] = repr(arg)[:120]
                    events.append(item)

                sys.setprofile(prof)
                try:
                    result = fn()
                finally:
                    sys.setprofile(None)
                return result, events

            copy = theme_copy()
            base = copy / "naroth"
            run_home = root / "e1-home"
            run_home.mkdir()
            first, first_events = run_profile(
                lambda: selfdev.self_develop(naroth_dir=base, home=run_home, level="Smart"))
            fn_counts = {}
            for item in first_events:
                fn_counts[item["fn"]] = fn_counts.get(item["fn"], 0) + 1
            build_events = [e for e in first_events if e["fn"] == "symbol_graph.build"]
            gap_events = [e for e in first_events if e["fn"] == "symbol_graph.gap_data"]
            who_events = [e for e in first_events if e["fn"] == "SymbolGraph.who_calls"]
            scan_events = [e for e in first_events if e["fn"] == "symbol_graph._scan_test_file"]
            parse_events = [e for e in first_events if e["fn"] == "ast.parse"]
            scan_parse = sorted(e["filename"] for e in parse_events if e["caller"] == "_scan_test_file")
            inspect_parse = sorted(e["filename"] for e in parse_events if e["caller"] == "_inspect_code")
            theme_fg_scan = [e for e in scan_events
                             if Path(e["path"]).name == "test_theme_fg.py"]
            naroth_cli_scan = [e for e in scan_events
                               if Path(e["path"]).name == "test_naroth_cli.py"]
            expected_skill = {
                "id": "source-change:naroth/naroth_cli/theme.py",
                "name": "source-change:naroth/naroth_cli/theme.py",
                "kind": "source-change",
                "file": "naroth/naroth_cli/theme.py",
                "language": "python",
                "evidence": "source-changed",
            }
            runs = sorted((copy / ".git" / "naroth-runs").iterdir())
            report = json.loads((runs[-1] / "report.json").read_text(encoding="utf-8"))
            planner = report.get("planner") or {}
            library_path = selfdev.skills_library_path(run_home, base)
            library_mode = library_path.stat().st_mode & 0o777 if library_path.is_file() else None
            library_dir_mode = (library_path.parent.stat().st_mode & 0o777
                                if library_path.parent.is_dir() else None)
            reloaded = skills.SkillLibrary(library_path).skills if library_path.is_file() else None
            rendered = selfdev.format_self_develop(first, "Smart")
            e1_ok = (
                fn_counts.get("symbol_graph.build") == 1
                and len(build_events) == 1
                and build_events[0]["called_pairs_none"] is False
                and build_events[0]["call_sites_none"] is False
                and build_events[0]["called_pairs_len"] is not None
                and build_events[0]["called_pairs_len"] > 0
                and build_events[0]["call_sites_len"] is not None
                and build_events[0]["call_sites_len"] > 0
                and ("theme", "_fg") in (build_events[0]["pairs"] or [])
                and fn_counts.get("symbol_graph.gap_data") == 1
                and len(gap_events) == 1
                and gap_events[0]["parsed_test_none"] is False
                and fn_counts.get("gap_discovery.called_functions", 0) == 0
                and fn_counts.get("gap_discovery.test_call_sites", 0) == 0
                and scan_parse == ["test_theme_fg.py"]
                and inspect_parse.count("test_naroth_cli.py") == 1
                and len(theme_fg_scan) == 1 and theme_fg_scan[0]["parsed_tree"] is False
                and len(naroth_cli_scan) == 1 and naroth_cli_scan[0]["parsed_tree"] is True
                and first.get("status") == "passed_unverified"
                and first.get("gap") == "theme-fg-operator-regression"
                and first.get("goal") == "Fix theme._fg so it combines the prefix and truecolor escape sequence."
                and first.get("strategy") == "example-repair"
                and first.get("real_pass") is True
                and first.get("gap_closed") is True
                and first.get("applied") is True
                and first.get("changed_files") == ["naroth/naroth_cli/theme.py"]
                and first.get("callers") == ["tests.test_theme_fg.T.test_fg"]
                and first.get("probe_detail") == "theme._fg uses a valid combination"
                and "tests.test_theme_fg.T.test_fg" in (first.get("call_count_detail") or "")
                and "2 counted calls" in (first.get("call_count_detail") or "")
                and first.get("recorded_skills") == [expected_skill]
                and first.get("skills") == [expected_skill]
                and library_path.is_file()
                and library_mode == 0o600
                and library_dir_mode == 0o700
                and reloaded == [expected_skill]
                and "source-change:naroth/naroth_cli/theme.py" in rendered
                and "2 counted calls" in rendered
                and planner.get("step_cap") == 4
                and isinstance(planner.get("steps"), int) and 0 < planner.get("steps") <= 4
                and report.get("changed_files") == ["naroth/naroth_cli/theme.py"]
                and any(e.get("module") == "theme" and e.get("function") == "_fg"
                        and e.get("ret") == ["tests.test_theme_fg.T.test_fg"]
                        and e.get("caller") == "_gap_with_callers" for e in who_events)
                and any(e.get("module") == "theme" and e.get("function") == "_fg"
                        and e.get("ret") == ["tests.test_theme_fg.T.test_fg"]
                        and e.get("caller") == "_attempt_known_gap" for e in who_events)
            )
            add("E1-REAL-SELFDEV-RUN-ONE-BUILD",
                "A real self_develop run calls symbol_graph.build once with the run's cached gap data, uses who_calls in gap discovery and the attempt gate, records the skill, and keeps the 4-step cap",
                e1_ok,
                f"fn_counts={fn_counts}; build_events={build_events}; gap_events={gap_events}; "
                f"scan_parse={scan_parse}; inspect_parse_count_test_naroth_cli={inspect_parse.count('test_naroth_cli.py')}; "
                f"scan_events={[(Path(e['path']).name, e['parsed_tree']) for e in scan_events]}; "
                f"who_calls events={[(e.get('caller'), e.get('module'), e.get('function'), e.get('ret')) for e in who_events]}; "
                f"result status={first.get('status')} gap={first.get('gap')} strategy={first.get('strategy')} "
                f"real_pass={first.get('real_pass')} gap_closed={first.get('gap_closed')} applied={first.get('applied')} "
                f"changed={first.get('changed_files')} callers={first.get('callers')} "
                f"probe_detail={first.get('probe_detail')!r} call_count_detail={first.get('call_count_detail')!r}; "
                f"recorded={first.get('recorded_skills')}; library_path={library_path.name} mode={oct(library_mode) if library_mode is not None else None} "
                f"dir_mode={oct(library_dir_mode) if library_dir_mode is not None else None}; "
                f"report planner step_cap={planner.get('step_cap')} steps={planner.get('steps')} attempts={planner.get('attempts')} "
                f"step_budget={planner.get('step_budget')}; rendered has skill={'source-change:naroth/naroth_cli/theme.py' in rendered} "
                f"has counted={'2 counted calls' in rendered}.")
            detail["E1"] = {"fn_counts": fn_counts, "build_events": build_events,
                            "gap_events": gap_events,
                            "who_calls_events": who_events[:20], "scan_events": [
                                {"path": Path(e["path"]).name, "parsed_tree": e["parsed_tree"]}
                                for e in scan_events],
                            "scan_parse": scan_parse,
                            "inspect_parse_test_file_count": inspect_parse.count("test_naroth_cli.py"),
                            "result": {k: first.get(k) for k in (
                                "status", "gap", "goal", "strategy", "real_pass", "gap_closed",
                                "applied", "changed_files", "callers", "probe_detail",
                                "call_count_detail", "recorded_skills", "skills", "error")},
                            "report_planner": {"step_cap": planner.get("step_cap"),
                                               "steps": planner.get("steps"),
                                               "attempts": planner.get("attempts"),
                                               "step_budget": planner.get("step_budget")},
                            "library_path": str(library_path), "library_mode": library_mode,
                            "library_dir_mode": library_dir_mode}

            # Second run: read the stored skill back from the per-repo library.
            (base / "tests" / "test_naroth_cli.py").unlink()
            second, second_events = run_profile(
                lambda: selfdev.self_develop(naroth_dir=base, home=run_home, level="Smart"))
            second_counts = {}
            for item in second_events:
                second_counts[item["fn"]] = second_counts.get(item["fn"], 0) + 1
            library_after = skills.SkillLibrary(library_path).skills
            second_rendered = selfdev.format_self_develop(second, "Smart")
            e1b_ok = (
                second.get("status") == "no_gap"
                and second.get("recorded_skills") == []
                and second.get("skills") == [expected_skill]
                and library_after == [expected_skill]
                and "source-change:naroth/naroth_cli/theme.py" in second_rendered
                and f"  {'recorded:':<14} none" in second_rendered
                and second_counts.get("symbol_graph.build") == 1
            )
            add("E1B-NEXT-RUN-SKILL-READBACK",
                "The next self_develop run reads the stored source-change skill back from the per-repository library and records nothing new",
                e1b_ok,
                f"second status={second.get('status')}; skills={second.get('skills')}; "
                f"recorded_skills={second.get('recorded_skills')}; library_after={library_after}; "
                f"second fn_counts={second_counts}; rendered_has_skill="
                f"{'source-change:naroth/naroth_cli/theme.py' in second_rendered}; "
                f"rendered_has_recorded_none={('  ' + 'recorded:'.ljust(14) + ' none') in second_rendered}.")
            detail["E1B"] = {"status": second.get("status"), "skills": second.get("skills"),
                             "recorded_skills": second.get("recorded_skills"),
                             "library_after": library_after,
                             "fn_counts": second_counts}

            # E2: skill gate cases (unit level).
            gate_results = {}
            cases = (
                ("source_plus_test", ["naroth/naroth_cli/theme.py", "tests/test_theme.py", "README.md"], {"status": "applied"}),
                ("test_only", ["tests/test_x.py", "web/app.test.js", "test_help.py"], {"status": "applied"}),
                ("non_source", ["README.md", "notes.txt"], {"status": "applied"}),
                ("not_applied", ["calc.py"], {"status": "not_applied"}),
                ("not_requested", ["calc.py"], {"status": "not_requested"}),
            )
            e2_bad = []
            for label, changed, apply_info in cases:
                library = skills.SkillLibrary()
                recorded = selfdev._record_run_skills(
                    library, {"changed_files": changed, "status": "passed_unverified"}, apply_info)
                gate_results[label] = {
                    "recorded": [item["file"] for item in recorded],
                    "library": [item["file"] for item in library.skills],
                }
                expected = ["naroth/naroth_cli/theme.py"] if label == "source_plus_test" else []
                if gate_results[label]["recorded"] != expected or gate_results[label]["library"] != expected:
                    e2_bad.append(label)
            library = skills.SkillLibrary()
            tester_rec = selfdev._record_run_skills(
                library, {"changed_files": ["tester.py", "tests/test_x.py"]}, {"status": "applied"})
            if [item["file"] for item in tester_rec] != ["tester.py"]:
                e2_bad.append("tester")
            add("E2-SKILL-GATE-CASES",
                "Skills record only for an applied run with a non-test source change; test-only, non-source and unapplied runs record nothing",
                not e2_bad,
                f"bad={e2_bad}; results={gate_results}; tester_recorded={[item['file'] for item in tester_rec]}.")
            detail["E2"] = {"results": gate_results, "tester": [item["file"] for item in tester_rec]}

            # ================= CLAIM 5: NEW TESTS AND HONESTY =================
            diff_names = sorted(
                line for line in git(["diff", "--name-status", f"{PARENT_HEAD}..{head}"]).strip().splitlines()
                if line
            )
            expected_diff = sorted([
                "M\tcollaboration/laptop-coding-cli.md",
                "M\tnaroth/naroth_cli/selfdev.py",
                "M\tnaroth/naroth_cli/skills.py",
                "M\tnaroth/naroth_cli/symbol_graph.py",
                "M\tnaroth/tests/cli_phase2_round93_tests.py",
                "A\tnaroth/tests/cli_phase2_round94_tests.py",
                "M\tnaroth/tests/test_naroth_cli.py",
            ])
            add("F1-CHANGED-FILES-PARENT",
                "Changed files match the expected Round 94 set and HEAD^ is aa47d547",
                diff_names == expected_diff and parent == PARENT_HEAD,
                f"HEAD={head}; HEAD^={parent}; diff {PARENT_HEAD[:7]}..{head[:7]} name-status={diff_names}.")
            detail["F1"] = {"head": head, "parent": parent, "diff": diff_names}

            test_path = TARGET / "naroth" / "tests" / "test_naroth_cli.py"
            size = test_path.stat().st_size
            cap = 1024 * 1024
            old_test_text = git(["show", f"{PARENT_HEAD}:naroth/tests/test_naroth_cli.py"])
            new_test_text = test_path.read_text(encoding="utf-8")
            old_funcs = function_dumps(ast.parse(old_test_text, filename="test_naroth_cli.py"))
            new_funcs = function_dumps(ast.parse(new_test_text, filename="test_naroth_cli.py"))
            missing = sorted(set(old_funcs) - set(new_funcs))
            altered = sorted(k for k in old_funcs if k in new_funcs and old_funcs[k] != new_funcs[k])
            added_funcs = sorted(set(new_funcs) - set(old_funcs))
            test_diff = git(["diff", f"{PARENT_HEAD}..{head}", "--", "naroth/tests/test_naroth_cli.py"])
            added_lines = [line for line in test_diff.splitlines()
                           if line.startswith("+") and not line.startswith("+++")]
            removed_lines = [line for line in test_diff.splitlines()
                             if line.startswith("-") and not line.startswith("---")]
            count_changed = ("-EXPECTED_CLI_TEST_COUNT = 556" in removed_lines
                             and "+EXPECTED_CLI_TEST_COUNT = 561" in added_lines)
            new_expected = None
            for node in ast.walk(ast.parse(new_test_text)):
                if (isinstance(node, ast.Assign) and len(node.targets) == 1
                        and isinstance(node.targets[0], ast.Name)
                        and node.targets[0].id == "EXPECTED_CLI_TEST_COUNT"
                        and isinstance(node.value, ast.Constant)):
                    new_expected = node.value.value
            add("F2-TEST-FILE-SIZE-BODIES",
                "test_naroth_cli.py is under 1 MiB; no old test body changed; only EXPECTED_CLI_TEST_COUNT 556 -> 561",
                size < cap and not missing and not altered and not added_funcs
                and new_expected == 561 and count_changed
                and len(old_funcs) == len(new_funcs),
                f"size={size} B; cap={cap} B (margin={cap - size} B); old/new functions={len(old_funcs)}/{len(new_funcs)}; "
                f"missing={missing}; added={added_funcs}; altered={altered}; new EXPECTED_CLI_TEST_COUNT={new_expected}; "
                f"count lines changed={count_changed}; added/removed lines={len(added_lines)}/{len(removed_lines)}.")
            detail["F2"] = {"size": size, "margin": cap - size, "missing": missing,
                            "added": added_funcs, "altered": altered,
                            "new_expected": new_expected,
                            "added_lines": added_lines, "removed_lines": removed_lines}

            round93_path = TARGET / "naroth" / "tests" / "cli_phase2_round93_tests.py"
            old93_text = git(["show", f"{PARENT_HEAD}:naroth/tests/cli_phase2_round93_tests.py"])
            new93_text = round93_path.read_text(encoding="utf-8")
            old93_funcs = function_dumps(ast.parse(old93_text))
            new93_funcs = function_dumps(ast.parse(new93_text))
            missing93 = sorted(set(old93_funcs) - set(new93_funcs))
            altered93 = sorted(k for k in old93_funcs if k in new93_funcs and old93_funcs[k] != new93_funcs[k])
            added93 = sorted(set(new93_funcs) - set(old93_funcs))
            r93_tree = ast.parse(new93_text)
            r93_base = None
            for node in r93_tree.body:
                if isinstance(node, ast.ClassDef) and node.name == "R93Mixin":
                    r93_base = [ast.unparse(base) for base in node.bases]
            diff93 = git(["diff", f"{PARENT_HEAD}..{head}", "--", "naroth/tests/cli_phase2_round93_tests.py"])
            diff93_added = [line for line in diff93.splitlines()
                            if line.startswith("+") and not line.startswith("+++")]
            diff93_removed = [line for line in diff93.splitlines()
                              if line.startswith("-") and not line.startswith("---")]
            add("F3-ROUND93-TEST-BODIES-UNCHANGED",
                "Round 93 test file changes only the R94Mixin import and R93Mixin base; all old test bodies are byte-identical",
                not missing93 and not added93 and not altered93
                and r93_base == ["R94Mixin"]
                and any("from tests.cli_phase2_round94_tests import R94Mixin" in line for line in diff93_added)
                and any("class R93Mixin(R94Mixin):" in line for line in diff93_added)
                and any("class R93Mixin:" == line.lstrip("-").strip() for line in diff93_removed),
                f"missing={missing93}; added={added93}; altered={altered93}; R93Mixin bases={r93_base}; "
                f"diff added={diff93_added}; diff removed={diff93_removed}.")
            detail["F3"] = {"missing": missing93, "added": added93, "altered": altered93,
                            "bases": r93_base, "added_lines": diff93_added,
                            "removed_lines": diff93_removed}

            round92_path = TARGET / "naroth" / "tests" / "cli_phase2_round92_tests.py"
            old92_text = git(["show", f"{PARENT_HEAD}:naroth/tests/cli_phase2_round92_tests.py"])
            new92_text = round92_path.read_text(encoding="utf-8")
            test_changed = sorted(
                line for line in git(["diff", "--name-status", f"{PARENT_HEAD}..{head}", "--", "naroth/tests"]).strip().splitlines()
                if line
            )
            expected_test_changed = sorted([
                "M\tnaroth/tests/cli_phase2_round93_tests.py",
                "A\tnaroth/tests/cli_phase2_round94_tests.py",
                "M\tnaroth/tests/test_naroth_cli.py",
            ])
            round94_text = (TARGET / "naroth" / "tests" / "cli_phase2_round94_tests.py").read_text(encoding="utf-8")
            r94_funcs = function_dumps(ast.parse(round94_text))
            r94_names = sorted(k.split(".", 1)[1] for k in r94_funcs
                               if k.startswith("R94Mixin.test_"))
            r94_file_ok = (
                len(r94_names) == 5
                and all(name.startswith("test_round94_") for name in r94_names)
                and not re.findall(r"@unittest\.skip\w*|@mock\.patch.*skip|expectedFailure", round94_text)
            )
            add("F4-OTHER-TESTS-NEW-ROUND94-FILE",
                "Only three test files changed; round92 is byte-identical; round94 mixin has exactly 5 real tests and no skips",
                test_changed == expected_test_changed
                and old92_text == new92_text
                and r94_file_ok,
                f"test diff={test_changed}; round92 bytes equal={old92_text == new92_text}; "
                f"round94 methods ({len(r94_names)})={r94_names}; round94_file_ok={r94_file_ok}.")
            detail["F4"] = {"test_diff": test_changed,
                            "round92_equal": old92_text == new92_text,
                            "r94_methods": r94_names}

            old_loader = inspect_tests(OLD_TARGET / "naroth", home)
            new_loader = inspect_tests(TARGET / "naroth", home)
            added_ids = sorted(set(new_loader["ids"]) - set(old_loader["ids"]))
            removed_ids = sorted(set(old_loader["ids"]) - set(new_loader["ids"]))
            r94_ids_match = all(any(method in test_id for test_id in added_ids)
                                for method in new_loader.get("r94_tests", []))
            loader_ok = (
                new_loader.get("count") == 561
                and old_loader.get("count") == 556
                and len(new_loader["ids"]) == len(set(new_loader["ids"])) == 561
                and new_loader.get("expected_count") == 561
                and len(added_ids) == 5 and not removed_ids
                and all("test_round94_" in test_id for test_id in added_ids)
                and r94_ids_match
                and new_loader.get("r93_bases") == ["R94Mixin"]
                and new_loader.get("r92_bases") == ["R93Mixin"]
                and "R94Mixin" in new_loader.get("mro", [])
                and "R93Mixin" in new_loader.get("mro", [])
                and "R92Mixin" in new_loader.get("mro", [])
                and len(new_loader.get("r94_tests", [])) == 5
                and len(new_loader.get("r93_tests", [])) == 8
                and len(new_loader.get("r92_tests", [])) == 12
                and not new_loader.get("error") and not old_loader.get("error")
            )
            add("F5-LOADER-561-IDS-R94-INHERITED",
                "Loader really loads 561 IDs (556 old + 5 Round 94), EXPECTED_CLI_TEST_COUNT is 561, R93Mixin inherits R94Mixin",
                loader_ok,
                f"old count={old_loader.get('count')}; new count={new_loader.get('count')}; loaded ids={len(new_loader['ids'])}; "
                f"EXPECTED_CLI_TEST_COUNT={new_loader.get('expected_count')}; added={added_ids}; removed={removed_ids}; "
                f"r94_ids_match={r94_ids_match}; R93Mixin bases={new_loader.get('r93_bases')}; "
                f"R92Mixin bases={new_loader.get('r92_bases')}; NarothCliTests bases={new_loader.get('bases')}; "
                f"mro has R94/R93/R92={'R94Mixin' in new_loader.get('mro', [])}/"
                f"{'R93Mixin' in new_loader.get('mro', [])}/{'R92Mixin' in new_loader.get('mro', [])}; "
                f"r94 tests={new_loader.get('r94_tests')}; r93 count={len(new_loader.get('r93_tests', []))}; "
                f"r92 count={len(new_loader.get('r92_tests', []))}; errors={new_loader.get('error')!r}/{old_loader.get('error')!r}.")
            detail["F5"] = {"old_count": old_loader.get("count"), "new_count": new_loader.get("count"),
                            "expected_count": new_loader.get("expected_count"),
                            "added_ids": added_ids, "removed_ids": removed_ids,
                            "r93_bases": new_loader.get("r93_bases"),
                            "r92_bases": new_loader.get("r92_bases"),
                            "bases": new_loader.get("bases"), "mro": new_loader.get("mro"),
                            "r94_tests": new_loader.get("r94_tests")}

            gap_path = TARGET / "naroth" / "naroth_cli" / "gap_discovery.py"
            gap_bytes = gap_path.read_bytes()
            gap_sha = hashlib.sha256(gap_bytes).hexdigest()
            old_gap_bytes = (OLD_TARGET / "naroth" / "naroth_cli" / "gap_discovery.py").read_bytes()
            gap_diff_parent = git(["diff", f"{PARENT_HEAD}..{head}", "--", "naroth/naroth_cli/gap_discovery.py"])
            add("F6-GAP-DISCOVERY-IDENTICAL",
                "gap_discovery.py is byte-identical to Round 93 and matches the required sha256",
                gap_sha == GAP_SHA256
                and hashlib.sha256(old_gap_bytes).hexdigest() == GAP_SHA256
                and gap_bytes == old_gap_bytes
                and gap_diff_parent == "",
                f"sha256={gap_sha} expected={GAP_SHA256}; bytes equal R93={gap_bytes == old_gap_bytes}; "
                f"diff from parent empty={gap_diff_parent == ''}.")
            detail["F6"] = {"sha256": gap_sha, "bytes_equal_r93": gap_bytes == old_gap_bytes}

            # stdlib only, no network/Ollama/secrets, socket block.
            product_imports = {}
            imports_ok = True
            local_names = {"naroth_cli"}
            for name in ("selfdev", "skills", "symbol_graph"):
                path = TARGET / "naroth" / "naroth_cli" / f"{name}.py"
                tree = ast.parse(path.read_text(encoding="utf-8"))
                mods = set()
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        mods.update(alias.name.split(".", 1)[0] for alias in node.names)
                    elif isinstance(node, ast.ImportFrom):
                        if node.level:
                            mods.add("." * node.level + (node.module or ""))
                        elif node.module:
                            mods.add(node.module.split(".", 1)[0])
                product_imports[name] = sorted(mods)
                for mod in mods:
                    if mod in local_names or mod.startswith("."):
                        continue
                    if mod == "__future__":
                        continue
                    if mod not in ALLOWED_STDLIB:
                        imports_ok = False
            all_diff = git(["diff", f"{PARENT_HEAD}..{head}"])
            added_all = [line[1:] for line in all_diff.splitlines()
                         if line.startswith("+") and not line.startswith("+++")]
            added_product = []
            current_file = ""
            for line in all_diff.splitlines():
                if line.startswith("+++ b/"):
                    current_file = line[6:]
                elif line.startswith("+") and not line.startswith("+++"):
                    if current_file in ("naroth/naroth_cli/selfdev.py", "naroth/naroth_cli/skills.py",
                                        "naroth/naroth_cli/symbol_graph.py"):
                        added_product.append(line[1:])
            network_re = re.compile(
                r"(?i)\b(?:requests|urllib|httpx|aiohttp|socket|ollama|openai|https?://|api[_-]?key|bearer|websocket)\b"
            )
            secret_re = re.compile(
                r"(?i)(?:sk-[a-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|BEGIN [A-Z ]*PRIVATE KEY)"
            )
            product_net_hits = sorted({m.group(0) for line in added_product for m in network_re.finditer(line)})
            all_net_hits = sorted({m.group(0) for line in added_all for m in network_re.finditer(line)})
            secret_hits = sorted({m.group(0) for line in added_all for m in secret_re.finditer(line)})
            socket_error = None
            try:
                with mock.patch.object(socket, "socket", side_effect=AssertionError("network call")):
                    symbol_graph._SCAN_CACHE.clear()
                    g_net = symbol_graph.build(base_b5)
                    skills.skills_for_report({"changed_files": ["a.py"]})
                    selfdev._record_run_skills(
                        skills.SkillLibrary(), {"changed_files": ["a.py"]}, {"status": "applied"})
                    if g_net.pairs != fresh_pairs_b5:
                        socket_error = f"graph changed under socket block: {g_net.pairs}"
            except Exception as exc:  # noqa: BLE001
                socket_error = repr(exc)
            add("F7-STDLIB-NO-NETWORK-NO-OLLAMA",
                "Changed product modules use only Python stdlib and local modules, added lines have no network/Ollama/secret tokens, and a socket block does not break the new code",
                imports_ok and not product_net_hits and not secret_hits and socket_error is None,
                f"product imports={product_imports}; imports_ok={imports_ok}; "
                f"product added-line network tokens={product_net_hits}; all added-line network tokens={all_net_hits}; "
                f"secret hits={secret_hits}; socket_block_error={socket_error}.")
            detail["F7"] = {"product_imports": product_imports, "imports_ok": imports_ok,
                            "product_net_hits": product_net_hits, "all_net_hits": all_net_hits,
                            "secret_hits": secret_hits, "socket_block_error": socket_error}

            status = git(["status", "--porcelain"]).strip()
            commit_info = git(["log", "-1", "--format=%H|%P|%s"]).strip()
            add("F8-WORKTREE-CLEAN-COMMIT",
                "Target worktree is clean at the claimed commit with parent aa47d547",
                status == "" and head == EXPECTED_HEAD and parent == PARENT_HEAD,
                f"status={status!r}; commit={commit_info}.")
            detail["F8"] = {"status": status, "commit": commit_info}

        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home

    failed = [c["id"] for c in checks if not c["passed"]]
    payload = {
        "checked_head": head,
        "expected_head": EXPECTED_HEAD,
        "parent_head": parent,
        "expected_parent": PARENT_HEAD,
        "passed": not failed,
        "failed": failed,
        "counts": {
            "total": len(checks),
            "pass": sum(1 for c in checks if c["outcome"] == "PASS"),
            "fail": sum(1 for c in checks if c["outcome"] == "FAIL"),
            "limit": sum(1 for c in checks if c["outcome"] == "LIMIT"),
        },
        "checks": checks,
        "detail": detail,
    }
    (HERE / "round94_attacks.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("ALL_CHECKS_PASS", payload["passed"], "FAILED", failed, flush=True)
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
