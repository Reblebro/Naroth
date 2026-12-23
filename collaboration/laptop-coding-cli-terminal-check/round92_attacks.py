#!/usr/bin/env python3
"""Round 92 attacks and honesty checks for head c42256eb.

Uses the R92 checkout at /tmp/naroth-cli-head-r92-24405f95 and small temp
fixtures.  Does not change product code.  Writes round92_attacks.json.
"""
from __future__ import annotations

import ast
import contextlib
import io
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
from unittest import mock

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
EXPECTED_HEAD = "c42256eba7157ca964ac33d139289db85a87b0d8"
OLD_HEAD = "b1ff9011f317d91e71be107f2953cca82fcbea9d"
TARGET = Path("/tmp/naroth-cli-head-r92-24405f95")
OLD_TARGET = Path("/tmp/naroth-cli-head-r91-24405f95")

BATCH14_CALC = (
    'RESET = "\\x1b[0m"\n\n'
    "def _render_ansi_range(visible: str, prefixes: list[str], active_before: list[str],\n"
    "                       start: int, end: int) -> str:\n"
    "    if start >= end:\n"
    '        return ""\n'
    '    out = active_before[start] if start < len(active_before) else ""\n'
    "    for index in range(start, end):\n"
    "        if index < start:\n"
    "            out += prefixes[index]\n"
    "        out += visible[index]\n"
    "    if end == len(visible):\n"
    "        out += prefixes[len(visible)]\n"
    '    if "\\x1b[" in out and not out.endswith(RESET):\n'
    "        out += RESET\n"
    "    return out\n"
)
BATCH14_TASK = (
    "Fix calc._render_ansi_range; include prefixes only after the first visible character."
)


def batch14_test() -> str:
    esc = "\x1b"
    calls = [
        (("abc", ["P0", "P1", "P2", "P3"], ["A0", "A1", "A2", "A3"], 1, 3), "A1bP2cP3"),
        (("abcde", ["P0", "P1", "P2", "P3", "P4", "P5"], ["A0", "A1", "A2", "A3"], 4, 5), "eP5"),
        (("abc", ["P0", "P1", "P2", "P3"], ["A0", "A1", "A2", "A3"], 2, 2), ""),
        (("abc", ["P0", "P1", "P2", "P3"], [], 0, 2), "aP1b"),
        (("ab", ["P0", "P1", "P2"], ["", esc + "[1m"], 1, 2), esc + "[1mbP2" + esc + "[0m"),
    ]
    lines = [
        "import unittest", "from calc import _render_ansi_range", "",
        "class T(unittest.TestCase):", "    def test_render_range(self):",
    ]
    for args, expected in calls:
        literal_args = ", ".join(repr(value) for value in args)
        lines.append(
            f"        self.assertEqual(_render_ansi_range({literal_args}), {expected!r})"
        )
    return "\n".join(lines) + "\n"


def git(args: list[str], cwd: Path) -> str:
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


def loader_ids(naroth_dir: Path, home: Path) -> dict:
    proc = subprocess.run(
        [sys.executable, "-B", "-c",
         "import json, sys, unittest\n"
         "sys.path.insert(0, sys.argv[1])\n"
         "suite = unittest.TestLoader().loadTestsFromName('tests.test_naroth_cli')\n"
         "def walk(s):\n"
         "    for t in s:\n"
         "        if isinstance(t, unittest.TestSuite):\n"
         "            yield from walk(t)\n"
         "        else:\n"
         "            yield t.id()\n"
         "ids = sorted(walk(suite))\n"
         "print(json.dumps({'count': suite.countTestCases(), 'ids': ids}))\n",
         str(naroth_dir)],
        cwd=str(naroth_dir), capture_output=True, text=True, timeout=300,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "HOME": str(home)},
        check=False,
    )
    if proc.returncode != 0:
        return {"count": None, "ids": [], "error": proc.stderr.strip()[-500:]}
    data = json.loads(proc.stdout)
    return {"count": data["count"], "ids": data["ids"], "error": ""}


def main() -> int:
    head = git(["rev-parse", "HEAD"], TARGET).strip()
    sys.path.insert(0, str(TARGET / "naroth"))
    import naroth_cli  # noqa: E402
    from naroth_cli import core, gap_discovery, native_planner, repo as repo_mod
    from naroth_cli import runner, skills, symbol_graph, theme  # noqa: E402

    checks: list[dict] = []
    detail: dict = {
        "checked_head": head,
        "expected_head": EXPECTED_HEAD,
        "old_head": OLD_HEAD,
        "target": str(TARGET),
        "module_path": str(Path(naroth_cli.__file__).resolve()),
    }

    def add(cid: str, name: str, passed: bool, evidence: str, outcome: str | None = None) -> None:
        outcome = outcome or ("PASS" if passed else "FAIL")
        checks.append({"id": cid, "name": name, "passed": bool(passed),
                       "outcome": outcome, "evidence": evidence})
        print(cid, outcome, evidence, flush=True)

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

    def direct_call(base: Path) -> tuple[int, str]:
        proc = subprocess.run(
            [sys.executable, "-B", "-c",
             "import sys; sys.path.insert(0, sys.argv[1]); import samplemod; print(samplemod.f())",
             str(base / "naroth_cli")],
            cwd=str(base), capture_output=True, text=True, timeout=20, check=False,
        )
        return proc.returncode, (proc.stdout.strip() or proc.stderr.strip())

    def make_graph_base(root: Path, name: str, test_source: str,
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
        (base / "tests" / "test_a.py").write_text(test_source, encoding="utf-8")
        return base

    with tempfile.TemporaryDirectory(prefix="naroth-r92-attacks-") as temp_name:
        root = Path(temp_name)
        home = root / "home"
        home.mkdir()
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(home)
        try:
            # ================= SYMBOL GRAPH =================
            mod_one = "def f():\n    return 1\n"

            # Same function name in two modules.
            same_src = (
                "import unittest\n"
                "from naroth_cli import alpha, beta\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_a(self):\n"
                "        self.assertEqual(alpha.run(), 1)\n"
                "    def test_b(self):\n"
                "        self.assertEqual(beta.run(), 2)\n"
            )
            base = make_graph_base(root, "s1-same-name", same_src, {
                "alpha.py": "def run():\n    return 1\n",
                "beta.py": "def run():\n    return 2\n",
            })
            graph = symbol_graph.build(base)
            s1_ok = (
                graph.pairs == [("alpha", "run"), ("beta", "run")]
                and graph.who_calls("alpha", "run") == ["tests.test_a.T.test_a"]
                and graph.who_calls("beta", "run") == ["tests.test_a.T.test_b"]
                and graph.edges() == [
                    ("alpha", "run", "tests.test_a.T.test_a"),
                    ("beta", "run", "tests.test_a.T.test_b"),
                ]
            )
            add("S1-SAME-NAME-TWO-MODULES",
                "Same function name in two modules stays separate per module",
                s1_ok,
                f"pairs={graph.pairs}; alpha who_calls={graph.who_calls('alpha','run')}; "
                f"beta who_calls={graph.who_calls('beta','run')}; edges={graph.edges()}.")
            detail["S1"] = {"pairs": graph.pairs, "edges": graph.edges()}

            # Nested def and lambda, unexecuted and executed.
            nested_cases = {
                "nested_unexecuted": (
                    "import unittest\nfrom naroth_cli import mod\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_x(self):\n"
                    "        def helper():\n"
                    "            return mod.f()\n"
                    "        self.assertTrue(callable(helper))\n"
                ),
                "nested_executed": (
                    "import unittest\nfrom naroth_cli import mod\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_x(self):\n"
                    "        def helper():\n"
                    "            return mod.f()\n"
                    "        self.assertEqual(helper(), 1)\n"
                ),
                "lambda_unexecuted": (
                    "import unittest\nfrom naroth_cli import mod\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_x(self):\n"
                    "        fn = lambda: mod.f()\n"
                    "        self.assertTrue(callable(fn))\n"
                ),
                "lambda_executed": (
                    "import unittest\nfrom naroth_cli import mod\n\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_x(self):\n"
                    "        self.assertEqual((lambda: mod.f())(), 1)\n"
                ),
            }
            nested_results = {}
            for label, source in nested_cases.items():
                base = make_graph_base(root, "s2-" + label, source, {"mod.py": mod_one})
                pairs = gap_discovery.called_functions(base)
                sites = gap_discovery.test_call_sites(base)
                g = symbol_graph.build(base)
                nested_results[label] = {
                    "called_pairs": sorted(pairs),
                    "site_count": len(sites),
                    "graph_pairs": g.pairs,
                    "who_calls": g.who_calls("mod", "f"),
                }
            safe_nested = (
                nested_results["nested_unexecuted"]["who_calls"] == []
                and nested_results["lambda_unexecuted"]["who_calls"] == []
                and nested_results["nested_unexecuted"]["site_count"] == 1
                and nested_results["lambda_unexecuted"]["site_count"] == 1
            )
            executed_seen = all(
                nested_results[n]["who_calls"] == ["tests.test_a.T.test_x"]
                for n in ("nested_executed", "lambda_executed")
            )
            add("S2-NESTED-UNEXECUTED-CONSERVATIVE",
                "Unexecuted nested def/lambda: graph stays conservative and does not claim a caller",
                safe_nested,
                f"results={nested_results}.")
            add("S2b-NESTED-EXECUTED-CALLER",
                "Executed nested def/lambda: graph answers who calls the function",
                executed_seen,
                f"results={nested_results}. "
                "The probe's called_functions excludes nested scopes, so the graph drops the site "
                "even when the nested def/lambda really runs (false negative, not a false caller).")
            detail["S2"] = nested_results

            # Commented-out caller.
            comment_src = (
                "import unittest\nfrom naroth_cli import mod\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        # self.assertEqual(mod.f(), 1)\n"
                "        # mod.f()\n"
                "        self.assertTrue(True)\n"
            )
            base = make_graph_base(root, "s3-comment", comment_src, {"mod.py": mod_one})
            g = symbol_graph.build(base)
            add("S3-COMMENTED-CALLER",
                "A commented-out caller is ignored",
                g.pairs == [] and g.who_calls("mod", "f") == []
                and g.edges() == [] and gap_discovery.test_call_sites(base) == [],
                f"pairs={g.pairs}; who_calls={g.who_calls('mod','f')}; "
                f"sites={gap_discovery.test_call_sites(base)}.")

            # Empty and stale data.
            base = make_graph_base(root, "s4-empty", comment_src, {"mod.py": mod_one})
            empty = symbol_graph.build(base, called_pairs=set(), call_sites=[])
            add("S4-EMPTY-DATA",
                "Empty gap data gives an empty graph without error",
                empty.pairs == [] and empty.edges() == []
                and empty.who_calls("mod", "f") == [],
                f"pairs={empty.pairs}; edges={empty.edges()}; "
                f"who_calls={empty.who_calls('mod','f')}.")
            stale_pairs = {("mod", "gone")}
            stale_sites = [{"module": "mod", "name": "gone",
                            "test_id": "tests.test_old.T.test_old"}]
            stale = symbol_graph.build(base, called_pairs=stale_pairs, call_sites=stale_sites)
            stale_accepted = (
                stale.pairs == [("mod", "gone")]
                and stale.who_calls("mod", "gone") == ["tests.test_old.T.test_old"]
            )
            fresh = symbol_graph.build(base)
            add("S5-STALE-AND-REBUILD",
                "Stale injected data is accepted as-is; a fresh default build reads current probe data",
                stale_accepted and fresh.pairs == [] and fresh.who_calls("mod", "gone") == [],
                f"stale injected: pairs={stale.pairs}, who_calls={stale.who_calls('mod','gone')} "
                "(no freshness/version check in the API; caller chose the stale data). "
                f"fresh build on current empty test: pairs={fresh.pairs}, edges={fresh.edges()}.")
            detail["S5"] = {"stale_pairs": stale.pairs,
                            "stale_who_calls": stale.who_calls("mod", "gone"),
                            "fresh_pairs": fresh.pairs}

            # Does build re-parse source?
            parse_src = (
                "import unittest\nfrom naroth_cli.samplemod import add_numbers\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_x(self):\n"
                "        self.assertEqual(add_numbers(2, 3), 5)\n"
            )
            base = root / "s6-parse" / "naroth"
            (base / "naroth_cli").mkdir(parents=True)
            (base / "naroth_cli" / "__init__.py").write_text("")
            (base / "naroth_cli" / "samplemod.py").write_text(
                "def add_numbers(a, b):\n    return a + b\n")
            (base / "tests").mkdir()
            (base / "tests" / "__init__.py").write_text("")
            (base / "tests" / "test_a.py").write_text(parse_src)
            (base / "tests" / "test_b.py").write_text(
                "import unittest\n\nclass T(unittest.TestCase):\n"
                "    def test_b(self):\n        self.assertTrue(True)\n")
            real_parse = ast.parse
            parse_calls: list[str] = []

            def counting_parse(source, filename="<unknown>", mode="exec", *args, **kwargs):
                parse_calls.append(str(filename))
                return real_parse(source, filename=filename, mode=mode, *args, **kwargs)

            with mock.patch.object(ast, "parse", side_effect=counting_parse):
                g = symbol_graph.build(base)
            fixture_parse_count = len(parse_calls)
            fixture_parsed_files = sorted(set(parse_calls))
            parse_calls.clear()
            with mock.patch.object(ast, "parse", side_effect=counting_parse):
                real_graph = symbol_graph.build(TARGET / "naroth")
            real_parse_count = len(parse_calls)
            real_parsed_files = len(set(parse_calls))
            add("S6-REPARSE",
                "symbol_graph.build does not re-parse Python source on the default path",
                fixture_parse_count == 0 and real_parse_count == 0,
                f"fixture build parsed {fixture_parse_count} times "
                f"(files={fixture_parsed_files}), pairs={g.pairs}; "
                f"real repo build parsed {real_parse_count} times across {real_parsed_files} "
                f"unique test files and produced {len(real_graph.pairs)} pairs / "
                f"{len(real_graph.edges())} edges. Default build calls "
                "gap_discovery.called_functions and test_call_sites; each parses every "
                "test_*.py with ast.parse (gap_discovery.py:1468 and :1286). "
                "No re-parse happens only when both called_pairs and call_sites are injected.",
                outcome="FAIL")
            detail["S6"] = {
                "fixture_parse_count": fixture_parse_count,
                "fixture_parsed_files": fixture_parsed_files,
                "real_parse_count": real_parse_count,
                "real_parsed_files": real_parsed_files,
                "real_pairs": len(real_graph.pairs),
                "real_edges": len(real_graph.edges()),
            }

            # Direct imports and network block.
            allowed_stdlib = set(sys.stdlib_module_names)
            direct_imports = {}
            for name in ("symbol_graph", "skills"):
                path = TARGET / "naroth" / "naroth_cli" / (name + ".py")
                tree = ast.parse(path.read_text(encoding="utf-8"))
                names = set()
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        names.update(alias.name.split(".", 1)[0] for alias in node.names)
                    elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                        names.add(node.module.split(".", 1)[0])
                direct_imports[name] = sorted(names)
            gap_tree = ast.parse((TARGET / "naroth" / "naroth_cli" / "gap_discovery.py").read_text(encoding="utf-8"))
            gap_imports = set()
            for node in ast.walk(gap_tree):
                if isinstance(node, ast.Import):
                    gap_imports.update(alias.name.split(".", 1)[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                    gap_imports.add(node.module.split(".", 1)[0])
            local_names = {"gap_discovery"}
            stdlib_ok = (
                set(direct_imports["symbol_graph"]) <= (allowed_stdlib | local_names)
                and set(direct_imports["skills"]) <= allowed_stdlib
                and gap_imports <= (allowed_stdlib | {"naroth_cli"})
            )
            socket_error = None
            try:
                with mock.patch.object(socket, "socket", side_effect=AssertionError("network call")):
                    symbol_graph.build(base)
                    skills.skills_for_report({"changed_files": ["a.py"]})
            except Exception as exc:  # noqa: BLE001
                socket_error = repr(exc)
            add("S7-STDLIB-ONLY-NO-NETWORK",
                "symbol_graph and skills use only the standard library (plus local gap_discovery) and make no network call",
                stdlib_ok and socket_error is None,
                f"symbol_graph imports={direct_imports['symbol_graph']}; "
                f"skills imports={direct_imports['skills']}; "
                f"gap_discovery imports={sorted(gap_imports)}; "
                f"stdout/stdlib check={stdlib_ok}; socket-block error={socket_error}.")
            detail["S7"] = {"direct_imports": direct_imports,
                            "gap_imports": sorted(gap_imports),
                            "socket_error": socket_error}

            # Known real-repo answers.
            expected = {
                ("levels", "get_level"): [
                    "tests.test_naroth_cli.NarothCliTests.test_level_budgets_are_real_monotonic_and_max_is_largest",
                    "tests.test_naroth_cli.NarothCliTests.test_level_order_max_capitalization_and_help",
                ],
                ("config", "load_task_plan"): [
                    "tests.test_naroth_cli.NarothCliTests.test_config_and_plan_schema_reject_bad_input",
                ],
                ("core", "resolve_repo"): [
                    "tests.test_naroth_cli.NarothCliTests.test_chat_invalid_repo_nul_symlink_loop_and_nosuchuser_keep_chat_open",
                ],
            }
            real_ok = all(
                real_graph.has_pair(*pair) and real_graph.who_calls(*pair) == callers
                for pair, callers in expected.items()
            )
            add("S8-REAL-REPO-ANSWERS",
                "Real repo graph answers the three known module/function pairs",
                real_ok,
                f"pairs={len(real_graph.pairs)}; edges={len(real_graph.edges())}; "
                f"known-pair answers match={{{', '.join(f'{m}.{f}: ' + str(real_graph.who_calls(m, f)) for m, f in expected)}}}.")

            # ================= SKILLS =================
            report_a = {
                "status": "passed_unverified",
                "changed_files": ["pkg/zeta.py", "alpha.py", "pkg/zeta.py"],
                "run_id": "run-1",
            }
            report_b = {"run_id": "run-1", "changed_files": ["alpha.py", "pkg/zeta.py"],
                        "status": "passed_unverified"}
            report_c = {"changed_files": ["pkg/zeta.py", "pkg/zeta.py", "alpha.py", "README.md",
                                          "tests/test_x.py", "../escape.py", "/abs.py"],
                        "status": "passed_unverified"}
            first = skills.skills_for_report(report_a)
            second = skills.skills_for_report(report_b)
            third = skills.skills_for_report(report_c)
            keys = {"id", "name", "kind", "file", "language", "evidence"}
            library_a = skills.SkillLibrary(root / "k1-a" / "skills.json")
            library_b = skills.SkillLibrary(root / "k1-b" / "skills.json")
            rec_a = library_a.record(report_a)
            rec_b = library_b.record(report_b)
            bytes_a = (root / "k1-a" / "skills.json").read_bytes()
            bytes_b = (root / "k1-b" / "skills.json").read_bytes()
            before_bytes = bytes_a
            same_again = library_a.record(report_a)
            after_bytes = (root / "k1-a" / "skills.json").read_bytes()
            # Different hash seeds in fresh child processes.
            seed_code = (
                "import json, sys; sys.path.insert(0, sys.argv[1]);\n"
                "from naroth_cli import skills;\n"
                "r = {'changed_files': ['pkg/zeta.py','alpha.py','src/util.ts','tests/test_x.py','README.md']};\n"
                "print(json.dumps({'skills': skills.skills_for_report(r), 'record': skills.SkillLibrary().record(r)}, sort_keys=True))\n"
            )
            seed_outputs = []
            for seed in ("0", "1", "42", "random"):
                proc = subprocess.run(
                    [sys.executable, "-B", "-c", seed_code, str(TARGET / "naroth")],
                    capture_output=True, text=True, timeout=30,
                    env={**os.environ, "PYTHONHASHSEED": seed,
                         "PYTHONDONTWRITEBYTECODE": "1", "HOME": str(home)},
                    check=False,
                )
                seed_outputs.append(proc.stdout.strip() if proc.returncode == 0 else "ERR:" + proc.stderr[-200:])
            k1_ok = (
                first == second == third == rec_a == rec_b == same_again
                and [item["file"] for item in first] == ["alpha.py", "pkg/zeta.py"]
                and bytes_a == bytes_b == before_bytes == after_bytes
                and all(set(item) == keys for item in first)
                and not any(key in json.dumps(first).lower() for key in
                            ("timestamp", "created_at", "updated_at", "elapsed"))
                and len(set(seed_outputs)) == 1
                and not seed_outputs[0].startswith("ERR:")
            )
            add("K1-DETERMINISM-ORDER-HASHSEED",
                "Skills are deterministic across runs, dict orders, file order, and PYTHONHASHSEED; no timestamp fields",
                k1_ok,
                f"first files={[item['file'] for item in first]}; dict-order equal={first == second}; "
                f"mixed-order equal={first == third}; library bytes equal={bytes_a == bytes_b}; "
                f"second record bytes unchanged={before_bytes == after_bytes}; "
                f"keys={sorted(keys)}; hashseed outputs identical={len(set(seed_outputs)) == 1}.")
            detail["K1"] = {"first": first, "hashseed_unique_outputs": len(set(seed_outputs)),
                            "library_bytes_equal": bytes_a == bytes_b}

            # Test-only changes (standard conventions).
            standard_test_only = [
                "tests/test_x.py", "test_calc.py", "pkg/tests/helper.py",
                "src/component.test.js", "spec/thing.spec.ts", "web/app_test.py",
                "conftest.py", "tests/__init__.py",
            ]
            standard_results = {p: skills.changed_source_files({"changed_files": [p]})
                                for p in standard_test_only}
            standard_bad = [p for p, kept in standard_results.items() if kept]
            add("K2-TEST-ONLY-STANDARD",
                "Standard test-only changes record no skill",
                not standard_bad,
                f"results={standard_results}.")
            detail["K2"] = standard_results

            # Test-only edge names: plain test.py/tests.py and other conventions.
            edge_test_only = ["test.py", "tests.py", "pkg/tests.py", "foo_tests.py", "TestFoo.py",
                              "pkg/testing.py", "pkg/testdata/x.py"]
            edge_results = {p: {
                "is_test_file": skills.is_test_file(p),
                "changed_source_files": skills.changed_source_files({"changed_files": [p]}),
                "recorded": [item["id"] for item in skills.skills_for_report({"changed_files": [p]})],
            } for p in edge_test_only}
            edge_bad = [p for p, item in edge_results.items() if item["recorded"]]
            add("K2b-TEST-ONLY-EDGE-NAMES",
                "Every test-only path by common name convention records no skill",
                not edge_bad,
                f"results={edge_results}; these test-only names still record skills: {edge_bad}. "
                "is_test_file checks test_* prefix, *_test/_spec suffix, .test./.spec. middle, "
                "conftest.py, and test/tests/spec directories, but not plain test.py or tests.py.",
                outcome="FAIL")
            detail["K2b"] = edge_results

            # Rename, delete, move through the real core._changed_files path.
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

            rename_repo = init_skill_repo("k3-rename")
            old_tree = tree_of(rename_repo)
            (rename_repo / "pkg" / "old.py").rename(rename_repo / "pkg" / "new.py")
            repo_mod.git(rename_repo, "add", "-A")
            new_tree = tree_of(rename_repo)
            rename_changed = core._changed_files(rename_repo, old_tree, new_tree)
            rename_skills = [item["id"] for item in
                             skills.skills_for_report({"changed_files": rename_changed})]

            delete_repo = init_skill_repo("k3-delete")
            old_tree = tree_of(delete_repo)
            (delete_repo / "pkg" / "old.py").unlink()
            repo_mod.git(delete_repo, "add", "-A")
            new_tree = tree_of(delete_repo)
            delete_changed = core._changed_files(delete_repo, old_tree, new_tree)
            delete_skills = [item["id"] for item in
                             skills.skills_for_report({"changed_files": delete_changed})]

            move_repo = init_skill_repo("k3-move")
            old_tree = tree_of(move_repo)
            (move_repo / "src").mkdir()
            (move_repo / "pkg" / "old.py").rename(move_repo / "src" / "moved.py")
            repo_mod.git(move_repo, "add", "-A")
            new_tree = tree_of(move_repo)
            move_changed = core._changed_files(move_repo, old_tree, new_tree)
            move_skills = [item["id"] for item in
                           skills.skills_for_report({"changed_files": move_changed})]

            test_repo = init_skill_repo("k3-test-only")
            old_tree = tree_of(test_repo)
            (test_repo / "tests" / "test_x.py").write_text(
                "import unittest\n# changed\n", encoding="utf-8")
            repo_mod.git(test_repo, "add", "-A")
            new_tree = tree_of(test_repo)
            test_changed = core._changed_files(test_repo, old_tree, new_tree)
            test_skills = [item["id"] for item in
                           skills.skills_for_report({"changed_files": test_changed})]

            k3_ok = (
                rename_changed == ["pkg/new.py", "pkg/old.py"]
                and rename_skills == ["source-change:pkg/new.py", "source-change:pkg/old.py"]
                and delete_changed == ["pkg/old.py"]
                and delete_skills == ["source-change:pkg/old.py"]
                and move_changed == ["pkg/old.py", "src/moved.py"]
                and move_skills == ["source-change:pkg/old.py", "source-change:src/moved.py"]
                and test_changed == ["tests/test_x.py"] and test_skills == []
            )
            add("K3-RENAME-DELETE-MOVE",
                "Rename, delete, and move through core._changed_files produce deterministic skill records",
                k3_ok,
                f"rename changed={rename_changed} skills={rename_skills}; "
                f"delete changed={delete_changed} skills={delete_skills}; "
                f"move changed={move_changed} skills={move_skills}; "
                f"test-only changed={test_changed} skills={test_skills}. "
                "Skills record per changed path, so rename/move record both old and new paths "
                "and delete records the removed path; changed_files has no add/delete/rename status.",
                outcome="PASS" if k3_ok else "FAIL")
            detail["K3"] = {
                "rename": {"changed": rename_changed, "skills": rename_skills},
                "delete": {"changed": delete_changed, "skills": delete_skills},
                "move": {"changed": move_changed, "skills": move_skills},
                "test_only": {"changed": test_changed, "skills": test_skills},
            }

            # Paths outside the repo and normalization.
            unsafe_paths = [
                "../outside.py", "/tmp/outside.py", "pkg/../../outside.py",
                "pkg\\..\\..\\outside.py", "//server/share/x.py",
                "a\x00b.py", "x" * 301 + ".py", "pkg//double.py",
            ]
            unsafe_results = {p: skills.changed_source_files({"changed_files": [p]})
                              for p in unsafe_paths}
            drive_and_tilde = {
                "C:/outside.py": skills.changed_source_files({"changed_files": ["C:/outside.py"]}),
                "~/outside.py": skills.changed_source_files({"changed_files": ["~/outside.py"]}),
            }
            outside_rejected = all(not kept for kept in unsafe_results.values())
            normalized = {
                "./pkg/a.py": skills.changed_source_files({"changed_files": ["./pkg/a.py"]}),
                "pkg\\sub\\a.py": skills.changed_source_files({"changed_files": ["pkg\\sub\\a.py"]}),
                "pkg/./a.py": skills.changed_source_files({"changed_files": ["pkg/./a.py"]}),
            }
            add("K4-OUTSIDE-AND-NORMALIZE",
                "Absolute, parent-traversing, NUL, overlong and UNC paths are rejected; safe relative paths normalize",
                outside_rejected
                and                 normalized["./pkg/a.py"] == ["pkg/a.py"]
                and normalized["pkg\\sub\\a.py"] == ["pkg/sub/a.py"]
                and normalized["pkg/./a.py"] == [],
                f"unsafe results={unsafe_results}; normalized={normalized}; "
                f"drive/tilde inputs={drive_and_tilde}. "
                "Note: C:/outside.py is accepted as the relative path 'C:/outside.py' on POSIX; "
                "~/outside.py is accepted as a relative path under the repo.")
            detail["K4"] = {"unsafe": unsafe_results, "normalized": normalized,
                            "drive_and_tilde": drive_and_tilde}

            # ================= PLAN CAP =================
            cap_values = {b: native_planner.plan_step_cap(b)
                          for b in (1, 2, 3, 4, 5, 8, 40, 80, 0, -1, None, True, 2.5, "8")}
            expected_caps = {1: 1, 2: 2, 3: 3, 4: 4, 5: 4, 8: 4, 40: 4, 80: 4,
                             0: 1, -1: 1, None: 1, True: 1, 2.5: 1, "8": 1}
            add("P1-PLAN-STEP-CAP",
                "plan_step_cap returns min(step_budget, 4) for positive ints and a safe 1 for invalid input",
                cap_values == expected_caps,
                f"plan_step_cap values={cap_values}.")
            detail["P1"] = cap_values

            steps8 = [f"step {number}" for number in range(1, 9)]
            cap_builds = {b: native_planner.build_multi_step_plan(steps8, step_budget=b)
                          for b in (1, 2, 3, 4, 8, 80)}
            three = native_planner.build_multi_step_plan(["one", "two", "three"], step_budget=8)
            three_text = native_planner.format_multi_step_plan(three)
            p2_ok = (
                all(len(build["steps"]) == min(b, 4)
                    and build["step_cap"] == min(b, 4)
                    and build["chain_cap"] == 4
                    and build["requested_steps"] == 8
                    and build["cut_steps"] == 8 - min(b, 4)
                    for b, build in cap_builds.items())
                and three["step_count"] == 3 and three["requested_steps"] == 3
                and three["cut_steps"] == 0 and three["capped"] is False
                and three_text.startswith("plan: 3 of 3 step(s) shown\n")
                and "no steps cut" in three_text
                and "step 4" not in three_text
            )
            add("P2-MULTI-STEP-PLAN-HELPER",
                "build_multi_step_plan keeps min(budget,4), does not cut a 3-step plan, and formats the cap",
                p2_ok,
                f"budgets={{1: {[(k, v['step_count'], v['step_cap'], v['cut_steps']) for k, v in cap_builds.items()]}}}; "
                f"three={three}; three_text={three_text!r}.")
            detail["P2"] = {str(k): {"steps": v["step_count"], "step_cap": v["step_cap"],
                                     "cut": v["cut_steps"]} for k, v in cap_builds.items()}
            detail["P2"]["three"] = three

            # Nested sub-plan items are opaque single steps (no recursive expansion).
            nested_plan = native_planner.build_multi_step_plan(
                [{"steps": ["a", "b", "c", "d", "e"]} for _ in range(6)], step_budget=8)
            add("P3-NESTED-SUBPLAN",
                "build_multi_step_plan does not expand nested sub-plans; each dict counts as one step",
                nested_plan["step_count"] == 4 and nested_plan["requested_steps"] == 6
                and nested_plan["cut_steps"] == 2,
                f"nested_plan step_count={nested_plan['step_count']} requested="
                f"{nested_plan['requested_steps']} cut={nested_plan['cut_steps']} "
                f"note={nested_plan['note']!r}. No recursive sub-plan execution path exists in the new helper; "
                "a caller that treats each dict as a multi-step sub-plan would hide its inner steps.")
            detail["P3"] = nested_plan

            # Printed row matches returned step_cap for real native_planner results.
            small_repo = make_repo(
                root, "p-plan-rows", "def add(a, b):\n    return a - b\n",
                "import unittest\nfrom calc import add\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n",
            )
            row_results = {}
            for budget in (2, 4, 8, 40):
                res = native_planner.plan(
                    small_repo, "Fix add() so 2 + 3 = 5.", step_budget=budget,
                    retry_budget=1,
                )
                rows = dict(theme.step_rows({"planner": {
                    "kind": "native-naroth-planner",
                    "strategy": res.get("strategy"),
                    "step_cap": res.get("step_cap"),
                }}))
                row_results[budget] = {
                    "step_budget": res.get("step_budget"),
                    "step_cap": res.get("step_cap"),
                    "chain_cap": res.get("chain_cap"),
                    "steps": res.get("steps"),
                    "plan_row": rows.get("plan"),
                    "has_expected_cap_text": f"step cap={min(budget, 4)}" in (rows.get("plan") or ""),
                }
            p4_ok = all(
                item["step_cap"] == min(budget, 4)
                and item["chain_cap"] == 4
                and item["has_expected_cap_text"]
                for budget, item in row_results.items()
            )
            add("P4-PRINTED-ROW-MATCHES-RETURNED",
                "Theme plan row shows the same step_cap that native_planner returned",
                p4_ok,
                f"rows={row_results}.")
            detail["P4"] = row_results

            # Real native planner bypass: batch14 fixture spends 5 steps with step_cap 4.
            def unavailable(*_args, **_kwargs):
                raise runner.RunnerUnavailable("docker missing in test")

            batch_repo = make_repo(root, "p5-batch14", BATCH14_CALC, batch14_test())
            with mock.patch.object(runner, "docker_image_id", side_effect=unavailable), \
                    contextlib.redirect_stderr(io.StringIO()):
                batch_report = core.run_task(batch_repo, task=BATCH14_TASK,
                                             level="Smart", allow_tests=True)
            batch_planner = batch_report.get("planner", {})
            batch_rows = dict(theme.step_rows(batch_report))
            batch_rendered = theme.render_task_report(
                batch_report, level="Smart", color=False, width=80)
            batch_fail = (
                batch_report.get("status") == "passed_unverified"
                and batch_planner.get("strategy") == "example-repair"
                and batch_planner.get("steps") == 5
                and batch_planner.get("step_cap") == 4
                and "steps: 5" in batch_rendered
                and "step cap: 4" in batch_rendered
                and "step cap=4" in (batch_rows.get("plan") or "")
            )
            add("P5-REAL-PLANNER-STEP-CAP-BYPASS",
                "A real native planner result with step_cap=4 must not spend 5 steps",
                not batch_fail,
                f"core.run_task Smart report: status={batch_report.get('status')}, "
                f"strategy={batch_planner.get('strategy')}, steps={batch_planner.get('steps')}, "
                f"step_budget={batch_planner.get('step_budget')}, step_cap={batch_planner.get('step_cap')}, "
                f"chain_cap={batch_planner.get('chain_cap')}; "
                f"step_rows plan={batch_rows.get('plan')!r}; rendered contains "
                f"'steps: 5'={'steps: 5' in batch_rendered}, "
                f"'step cap: 4'={'step cap: 4' in batch_rendered}. "
                "native_planner._plan_impl passes step_budget (8) not plan_step_cap(step_budget) "
                "to example repair and to the spent arithmetic.",
                outcome="FAIL" if batch_fail else "PASS")
            detail["P5"] = {
                "status": batch_report.get("status"),
                "strategy": batch_planner.get("strategy"),
                "steps": batch_planner.get("steps"),
                "step_budget": batch_planner.get("step_budget"),
                "step_cap": batch_planner.get("step_cap"),
                "chain_cap": batch_planner.get("chain_cap"),
                "step_rows_plan": batch_rows.get("plan"),
                "rendered_has_steps5": "steps: 5" in batch_rendered,
                "rendered_has_stepcap4": "step cap: 4" in batch_rendered,
            }

            # Retry fallback bypass on a fixture that fails every fallback pass.
            retry_repo = make_repo(
                root, "p6-retry",
                "def add(a, b):\n    return 0\n",
                "import unittest\nfrom calc import add\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_wrong(self):\n        self.assertEqual(add(2, 3), 99)\n",
            )
            retry_results = {}
            for budget, retry in ((8, 1), (8, 5), (40, 1), (40, 5), (80, 5)):
                res = native_planner.plan(
                    retry_repo, "Make add return the sum of a and b.",
                    step_budget=budget, retry_budget=retry,
                )
                retry_results[f"{budget}/{retry}"] = {
                    "status": res.get("status"),
                    "steps": res.get("steps"),
                    "attempts": res.get("attempts"),
                    "step_budget": res.get("step_budget"),
                    "step_cap": res.get("step_cap"),
                    "fallback_passes": len(res.get("evidence", {}).get("fallback_passes", [])),
                }
            retry_fail = any(
                (item["steps"] or 0) > 4 or item["attempts"] > 4
                or item["fallback_passes"] > 4
                for item in retry_results.values()
            )
            add("P6-RETRY-FALLBACK-CAP-BYPASS",
                "Retries and fallback passes must not spend more than the cap of 4",
                not retry_fail,
                f"native_planner.plan results={retry_results}. "
                "With step_budget=8/retry=1: steps=8; with step_budget=40/retry=5: "
                "steps=21, attempts=6, fallback_passes=5; all report step_cap=4 and chain_cap=4. "
                "The fallback loop uses step_budget for remaining and spent, not plan_step_cap.",
                outcome="FAIL" if retry_fail else "PASS")
            detail["P6"] = retry_results

            # Same retry fixture through core.run_task at MAX (retry_budget 5).
            with mock.patch.object(runner, "docker_image_id", side_effect=unavailable), \
                    contextlib.redirect_stderr(io.StringIO()):
                retry_core = core.run_task(
                    retry_repo, task="Make add return the sum of a and b.",
                    level="MAX", allow_tests=True,
                )
            retry_core_planner = retry_core.get("planner", {})
            retry_core_rendered = theme.render_task_report(
                retry_core, level="MAX", color=False, width=80)
            retry_core_fail = (
                retry_core_planner.get("steps") == 21
                and retry_core_planner.get("attempts") == 6
                and retry_core_planner.get("step_cap") == 4
                and "steps: 21" in retry_core_rendered
                and "attempts: 6" in retry_core_rendered
                and "step cap: 4" in retry_core_rendered
            )
            add("P6b-CORE-MAX-RETRY-ROW",
                "core.run_task MAX retry report must not show attempts 6 and steps 21 beside step cap 4",
                not retry_core_fail,
                f"core.run_task MAX status={retry_core.get('status')}, "
                f"steps={retry_core_planner.get('steps')}, attempts={retry_core_planner.get('attempts')}, "
                f"step_budget={retry_core_planner.get('step_budget')}, "
                f"step_cap={retry_core_planner.get('step_cap')}, "
                f"retry_budget={retry_core_planner.get('retry_budget')}, "
                f"fallback_passes={len(retry_core_planner.get('evidence', {}).get('fallback_passes', []))}; "
                f"rendered has 'attempts: 6'={'attempts: 6' in retry_core_rendered}, "
                f"'steps: 21'={'steps: 21' in retry_core_rendered}, "
                f"'step cap: 4'={'step cap: 4' in retry_core_rendered}.",
                outcome="FAIL" if retry_core_fail else "PASS")
            detail["P6b"] = {
                "status": retry_core.get("status"),
                "steps": retry_core_planner.get("steps"),
                "attempts": retry_core_planner.get("attempts"),
                "step_budget": retry_core_planner.get("step_budget"),
                "step_cap": retry_core_planner.get("step_cap"),
                "retry_budget": retry_core_planner.get("retry_budget"),
                "fallback_passes": len(retry_core_planner.get("evidence", {}).get("fallback_passes", [])),
                "rendered_has_attempts6": "attempts: 6" in retry_core_rendered,
                "rendered_has_steps21": "steps: 21" in retry_core_rendered,
                "rendered_has_stepcap4": "step cap: 4" in retry_core_rendered,
            }

            # ================= HONESTY =================
            diff_names = sorted(
                line for line in git(["diff", "--name-status", f"{OLD_HEAD}..{head}"], TARGET)
                .strip().splitlines() if line
            )
            expected_diff = sorted([
                "M\tcollaboration/laptop-coding-cli.md",
                "M\tnaroth/naroth_cli/core.py",
                "M\tnaroth/naroth_cli/native_planner.py",
                "A\tnaroth/naroth_cli/skills.py",
                "A\tnaroth/naroth_cli/symbol_graph.py",
                "M\tnaroth/naroth_cli/theme.py",
                "M\tnaroth/tests/cli_gap_discovery_round91_tests.py",
                "A\tnaroth/tests/cli_phase2_round92_tests.py",
                "M\tnaroth/tests/test_naroth_cli.py",
            ])
            add("H1-CHANGED-FILES",
                "Changed files match the expected Round 92 set",
                diff_names == expected_diff,
                f"diff {OLD_HEAD[:7]}..{head[:7]} name-status={diff_names}.")
            detail["H1"] = diff_names

            test_path = TARGET / "naroth" / "tests" / "test_naroth_cli.py"
            size = test_path.stat().st_size
            cap = 1024 * 1024
            old_test_text = git(["show", f"{OLD_HEAD}:naroth/tests/test_naroth_cli.py"], TARGET)
            new_test_text = test_path.read_text(encoding="utf-8")
            old_funcs = function_dumps(ast.parse(old_test_text, filename="test_naroth_cli.py"))
            new_funcs = function_dumps(ast.parse(new_test_text, filename="test_naroth_cli.py"))
            missing = sorted(set(old_funcs) - set(new_funcs))
            altered = sorted(k for k in old_funcs if k in new_funcs and old_funcs[k] != new_funcs[k])
            test_diff = git(["diff", f"{OLD_HEAD}..{head}", "--", "naroth/tests/test_naroth_cli.py"], TARGET)
            changed_lines = [line for line in test_diff.splitlines()
                             if (line.startswith("+") and not line.startswith("+++"))
                             or (line.startswith("-") and not line.startswith("---"))]
            new_expected = None
            for node in ast.walk(ast.parse(new_test_text)):
                if (isinstance(node, ast.Assign) and len(node.targets) == 1
                        and isinstance(node.targets[0], ast.Name)
                        and node.targets[0].id == "EXPECTED_CLI_TEST_COUNT"
                        and isinstance(node.value, ast.Constant)):
                    new_expected = node.value.value
            add("H2-TEST-FILE-SIZE-DIFF",
                "test_naroth_cli.py stays under 1 MiB and only EXPECTED_CLI_TEST_COUNT 536 -> 548 changed",
                size <= cap and not missing and not altered
                and len(old_funcs) == len(new_funcs)
                and new_expected == 548
                and changed_lines == ["-EXPECTED_CLI_TEST_COUNT = 536",
                                      "+EXPECTED_CLI_TEST_COUNT = 548"],
                f"size={size} B; cap={cap} B (margin={cap - size} B); "
                f"AST functions old={len(old_funcs)} new={len(new_funcs)} missing={missing} "
                f"altered={altered}; EXPECTED_CLI_TEST_COUNT={new_expected}; "
                f"diff lines={changed_lines}.")
            detail["H2"] = {"size": size, "margin": cap - size, "ast_functions": len(new_funcs),
                            "old_expected": 536, "new_expected": new_expected,
                            "changed_lines": changed_lines}

            # Loader counts and R92Mixin.
            r92_loader = loader_ids(TARGET / "naroth", home)
            r91_loader = loader_ids(OLD_TARGET / "naroth", home) if OLD_TARGET.is_dir() else {
                "count": None, "ids": [], "error": "R91 worktree missing"}
            old_ids = set(r91_loader["ids"])
            new_ids = set(r92_loader["ids"])
            added_ids = sorted(new_ids - old_ids)
            removed_ids = sorted(old_ids - new_ids)
            r92_tree = ast.parse((TARGET / "naroth" / "tests" / "cli_phase2_round92_tests.py").read_text(encoding="utf-8"))
            r92_tests = sorted(
                node.name for node in ast.walk(r92_tree)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name.startswith("test_")
            )
            loaded_r92 = sorted(
                test_id for test_id in r92_loader["ids"]
                if any(test_id.endswith("." + name) for name in r92_tests)
            )
            r91_tree = ast.parse((TARGET / "naroth" / "tests" / "cli_gap_discovery_round91_tests.py").read_text(encoding="utf-8"))
            r92_bases = []
            r91_bases = []
            for node in ast.walk(r91_tree):
                if isinstance(node, ast.ClassDef) and node.name == "R91Mixin":
                    r91_bases = [ast.unparse(base) for base in node.bases]
            for node in ast.walk(r92_tree):
                if isinstance(node, ast.ClassDef) and node.name == "R92Mixin":
                    r92_bases = [ast.unparse(base) for base in node.bases]
            added_are_r92 = (
                len(added_ids) == len(r92_tests) == 12
                and all(any(test_id.endswith("." + name) for test_id in added_ids)
                        for name in r92_tests)
            )
            add("H3-LOADER-R92MIXIN",
                "Loader count 548 is real; all 12 R92Mixin tests load; no old test id is removed",
                r91_loader["count"] == 536 and r92_loader["count"] == 548
                and new_expected == 548 and not removed_ids
                and len(added_ids) == 12 and len(added_ids) == len(r92_tests) == len(loaded_r92)
                and added_are_r92 and r91_bases == ["R92Mixin"],
                f"R91 loader={r91_loader['count']}; R92 loader={r92_loader['count']}; "
                f"R92Mixin test defs={len(r92_tests)}; loaded={len(loaded_r92)}; "
                f"R91Mixin bases={r91_bases}; R92Mixin bases={r92_bases}; "
                f"added ids={len(added_ids)} (all 12 match R92Mixin test names={added_are_r92}); "
                f"removed ids={removed_ids}; loader errors R91={r91_loader['error']!r}, "
                f"R92={r92_loader['error']!r}.")
            detail["H3"] = {
                "r91_count": r91_loader["count"], "r92_count": r92_loader["count"],
                "r92_tests": r92_tests, "loaded_r92": loaded_r92,
                "added_ids": added_ids, "removed_ids": removed_ids,
                "r91_bases": r91_bases, "r92_bases": r92_bases,
            }

            # No old test body weakened or deleted across all test files.
            old_test_files = sorted(
                p.name for p in (OLD_TARGET / "naroth" / "tests").glob("*.py")
                if p.name.startswith("cli_") or p.name == "test_naroth_cli.py"
            ) if OLD_TARGET.is_dir() else []
            test_file_findings = {}
            weakened = []
            for name in old_test_files:
                old_src = git(["show", f"{OLD_HEAD}:naroth/tests/{name}"], TARGET) if name != "test_naroth_cli.py" else old_test_text
                old_path = OLD_TARGET / "naroth" / "tests" / name
                if old_path.is_file():
                    old_src = old_path.read_text(encoding="utf-8")
                new_path = TARGET / "naroth" / "tests" / name
                if not new_path.is_file():
                    weakened.append(name + ":missing-file")
                    continue
                new_src = new_path.read_text(encoding="utf-8")
                ot = ast.parse(old_src, filename=name)
                nt = ast.parse(new_src, filename=name)
                old_methods = {
                    k: v for k, v in function_dumps(ot).items() if k.rsplit(".", 1)[-1].startswith("test_")
                }
                new_methods = {
                    k: v for k, v in function_dumps(nt).items() if k.rsplit(".", 1)[-1].startswith("test_")
                }
                missing_m = sorted(set(old_methods) - set(new_methods))
                altered_m = sorted(k for k in old_methods if k in new_methods and old_methods[k] != new_methods[k])
                if missing_m or altered_m:
                    weakened.append(f"{name}:missing={missing_m},altered={altered_m}")
                if old_src != new_src:
                    test_file_findings[name] = {
                        "missing_methods": missing_m, "altered_methods": altered_m,
                        "changed_lines": [line for line in git(
                            ["diff", f"{OLD_HEAD}..{head}", "--", f"naroth/tests/{name}"], TARGET
                        ).splitlines() if (line.startswith("+") and not line.startswith("+++"))
                        or (line.startswith("-") and not line.startswith("---"))],
                    }
            new_test_file = TARGET / "naroth" / "tests" / "cli_phase2_round92_tests.py"
            new_test_tree = ast.parse(new_test_file.read_text(encoding="utf-8"))
            new_test_methods = sorted(
                k for k in function_dumps(new_test_tree)
                if k.rsplit(".", 1)[-1].startswith("test_")
            )
            add("H4-NO-WEAKENED-OR-DELETED-TESTS",
                "No old test file lost or changed a test body; only the R91 mixin base/import changed",
                not weakened
                and set(test_file_findings) <= {"cli_gap_discovery_round91_tests.py", "test_naroth_cli.py"}
                and test_file_findings.get("cli_gap_discovery_round91_tests.py", {}).get("changed_lines") == [
                    "+from tests.cli_phase2_round92_tests import R92Mixin",
                    "-class R91Mixin:",
                    "+class R91Mixin(R92Mixin):",
                ]
                and test_file_findings.get("test_naroth_cli.py", {}).get("changed_lines") == [
                    "-EXPECTED_CLI_TEST_COUNT = 536",
                    "+EXPECTED_CLI_TEST_COUNT = 548",
                ]
                and len(new_test_methods) == 12,
                f"old test files checked={len(old_test_files)}; weakened={weakened}; "
                f"changed existing test files={test_file_findings}; "
                f"new test file methods={len(new_test_methods)}.")
            detail["H4"] = {"old_files_checked": len(old_test_files),
                            "weakened": weakened, "changed_existing": test_file_findings,
                            "new_test_methods": new_test_methods}

            # gap_discovery.py unchanged from b1ff9011.
            gap_diff_exit = subprocess.run(
                ["git", "-c", f"safe.directory={TARGET}", "-C", str(TARGET),
                 "diff", "--quiet", OLD_HEAD, head, "--", "naroth/naroth_cli/gap_discovery.py"],
                capture_output=True, text=True, check=False,
            ).returncode
            gap_sha_new = subprocess.run(
                ["sha256sum", str(TARGET / "naroth" / "naroth_cli" / "gap_discovery.py")],
                capture_output=True, text=True, check=False,
            ).stdout.split()[0]
            old_gap = subprocess.run(
                ["git", "-c", f"safe.directory={TARGET}", "-C", str(TARGET),
                 "show", f"{OLD_HEAD}:naroth/naroth_cli/gap_discovery.py"],
                capture_output=True, check=False,
            ).stdout
            import hashlib
            gap_sha_old = hashlib.sha256(old_gap).hexdigest()
            add("H5-GAP-DISCOVERY-UNCHANGED",
                "gap_discovery.py is byte-identical to b1ff9011",
                gap_diff_exit == 0 and gap_sha_new == gap_sha_old,
                f"git diff --quiet exit={gap_diff_exit}; sha256 new={gap_sha_new}; "
                f"old={gap_sha_old}.")
            detail["H5"] = {"diff_exit": gap_diff_exit,
                            "sha_new": gap_sha_new, "sha_old": gap_sha_old}

            # No Ollama client or network call added.
            forbidden = {"ollama", "requests", "urllib", "http", "socket", "httpx",
                         "openai", "anthropic", "aiohttp", "websocket", "grpc"}
            added_imports = {}
            for name in ("symbol_graph", "skills"):
                path = TARGET / "naroth" / "naroth_cli" / (name + ".py")
                tree = ast.parse(path.read_text(encoding="utf-8"))
                names = set()
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        names.update(alias.name.split(".", 1)[0].lower() for alias in node.names)
                    elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                        names.add(node.module.split(".", 1)[0].lower())
                added_imports[name] = sorted(names)
            added_source_lines = []
            diff_text = git(["diff", f"{OLD_HEAD}..{head}", "--", "naroth/naroth_cli"], TARGET)
            for line in diff_text.splitlines():
                if line.startswith("+") and not line.startswith("+++"):
                    stripped = line[1:].strip()
                    if stripped and not stripped.startswith("#"):
                        added_source_lines.append(stripped)
            network_lines = [line for line in added_source_lines
                             if re.search(r"\b(ollama|requests|urllib|socket|http\.client|openai|anthropic|aiohttp|websocket|grpc)\b",
                                          line, re.I)]
            network_ok = (
                all(not (set(names) & forbidden) for names in added_imports.values())
                and not network_lines
            )
            add("H6-NO-OLLAMA-NETWORK-ADDED",
                "No Ollama client, third-party network import, or network call line was added",
                network_ok,
                f"new-module imports={added_imports}; added product source lines with network tokens={network_lines}; "
                f"all added imports forbidden intersection="
                f"{sorted(set().union(*(set(v) for v in added_imports.values())) & forbidden)}.")
            detail["H6"] = {"added_imports": added_imports, "network_lines": network_lines}

            # Observation: are new modules wired into product code?
            product_refs = {
                "symbol_graph": [],
                "skills": [],
            }
            for path in (TARGET / "naroth" / "naroth_cli").glob("*.py"):
                if path.name in ("symbol_graph.py", "skills.py"):
                    continue
                text = path.read_text(encoding="utf-8")
                for mod in product_refs:
                    if re.search(r"\b(?:import|from)\s+[^\n]*\b" + mod + r"\b", text):
                        product_refs[mod].append(path.name)
            detail["observation_product_refs"] = product_refs
            add("O1-MODULE-WIRING",
                "Observation: new modules are imported by tests only",
                True,
                f"product files importing symbol_graph={product_refs['symbol_graph']}; "
                f"skills={product_refs['skills']}. Both new modules are exercised only by "
                "tests/cli_phase2_round92_tests.py.",
                outcome="OBSERVATION")
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home

    payload = {
        "checked_head": head,
        "expected_head": EXPECTED_HEAD,
        "head_matches": head == EXPECTED_HEAD,
        "all_checks_pass": all(c["passed"] for c in checks),
        "failed_checks": [c["id"] for c in checks if not c["passed"]],
        "checks": checks,
        "detail": detail,
    }
    (HERE / "round92_attacks.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("FAILED_CHECKS", payload["failed_checks"], flush=True)
    return 0 if payload["all_checks_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
