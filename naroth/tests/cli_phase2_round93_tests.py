"""Round 93 tests: real 4-step cap, cached symbol graph, and test-name skills."""
from __future__ import annotations

import ast
import os
from pathlib import Path
from unittest import mock

from naroth_cli import gap_discovery, native_planner, skills, symbol_graph, theme
from tests.cli_phase2_round94_tests import R94Mixin

_BATCH14_RANGE_CALC = (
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
_BATCH14_RANGE_TEST = (
    "import unittest\nfrom calc import _render_ansi_range\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_render_range(self):\n"
    "        esc = '\\x1b'\n"
    "        self.assertEqual(_render_ansi_range('abc', ['P0', 'P1', 'P2', 'P3'], "
    "['A0', 'A1', 'A2', 'A3'], 1, 3), 'A1bP2cP3')\n"
    "        self.assertEqual(_render_ansi_range('abcde', ['P0', 'P1', 'P2', 'P3', 'P4', 'P5'], "
    "['A0', 'A1', 'A2', 'A3'], 4, 5), 'eP5')\n"
    "        self.assertEqual(_render_ansi_range('abc', ['P0', 'P1', 'P2', 'P3'], "
    "['A0', 'A1', 'A2', 'A3'], 2, 2), '')\n"
    "        self.assertEqual(_render_ansi_range('abc', ['P0', 'P1', 'P2', 'P3'], [], 0, 2), 'aP1b')\n"
    "        self.assertEqual(_render_ansi_range('ab', ['P0', 'P1', 'P2'], "
    "['', esc + '[1m'], 1, 2), esc + '[1mbP2' + esc + '[0m')\n"
)
_RETRY_CALC = "def add(a, b):\n    return 0\n"
_RETRY_TEST = (
    "import unittest\nfrom calc import add\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_wrong(self):\n"
    "        self.assertEqual(add(2, 3), 99)\n"
)
_THREE_STEP_CALC = "def ratio(a, b):\n    return a + b\n"
_THREE_STEP_TEST = (
    "import unittest\nfrom calc import ratio\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_ratio(self):\n"
    "        self.assertEqual(ratio(7, 2), 3)\n"
    "        self.assertEqual(ratio(9, 3), 3)\n"
    "        self.assertEqual(ratio(5, 2), 2)\n"
)


def _r93_graph_fixture(root, name):
    base = root / name / "naroth"
    (base / "naroth_cli").mkdir(parents=True)
    (base / "tests").mkdir()
    (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
    (base / "naroth_cli" / "alpha.py").write_text(
        "def one():\n    return 1\n\ndef two():\n    return 2\n",
        encoding="utf-8",
    )
    test_file = base / "tests" / "test_alpha.py"
    test_file.write_text(
        "import unittest\nfrom naroth_cli import alpha\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_plain(self):\n"
        "        self.assertEqual(alpha.one(), 1)\n"
        '        text = "alpha.two()"\n'
        "        self.assertEqual(len(text), 12)\n"
        "    def test_nested(self):\n"
        "        def inner():\n"
        "            return alpha.two()\n"
        "        self.assertEqual(inner(), 2)\n"
        "    def test_lambda(self):\n"
        "        fn = lambda: alpha.two()\n"
        "        self.assertEqual(fn(), 2)\n",
        encoding="utf-8",
    )
    return base, test_file


class R93Mixin(R94Mixin):
    def test_round93_batch14_fixture_stops_at_cap_and_report_agrees(self):
        repo = self.make_repo(
            calc=_BATCH14_RANGE_CALC, test=_BATCH14_RANGE_TEST,
            name="r93-batch14-range-repo",
        )
        task = (
            "Fix calc._render_ansi_range; include prefixes only after the first "
            "visible character."
        )
        report = self.run_task_direct(repo, task, level="Smart")
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        planner = report["planner"]
        self.assertEqual(planner["strategy"], "example-repair")
        self.assertEqual(planner["step_budget"], 8)
        self.assertEqual(planner["step_cap"], 4)
        self.assertEqual(planner["steps"], 3)
        self.assertLessEqual(planner["steps"], 4)
        self.assertEqual(planner["attempts"], 1)
        self.assertEqual(planner["evidence"]["expression"], "index > start")
        self.assertEqual(report["changed_files"], ["calc.py"])
        self.assertEqual(
            (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"),
            _BATCH14_RANGE_CALC.replace("if index < start:", "if index > start:"),
        )
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"), _BATCH14_RANGE_CALC)
        rows = dict(theme.step_rows(report))
        self.assertIn("step cap=4", rows["plan"])
        rendered = theme.render_task_report(report, level="Smart", color=False, width=80)
        self.assertIn("steps: 3", rendered)
        self.assertIn("step cap: 4", rendered)
        self.assertIn("step cap=4", rendered)
        self.assertNotIn("steps: 5", rendered)
        self.assertNotIn("NOT_PLANNED", rendered)

    def test_round93_retry_fixture_plan_and_task_stop_at_cap(self):
        repo = self.make_repo(calc=_RETRY_CALC, test=_RETRY_TEST, name="r93-retry-cap-repo")
        task = "Make add return the sum of a and b."
        command = ["python3", "-B", "-m", "unittest", "-q"]
        plan = native_planner.plan(
            repo, task, step_budget=40, retry_budget=5, test_command=command,
        )
        self.assertEqual(plan["status"], "unsupported")
        self.assertEqual(plan["step_budget"], 40)
        self.assertEqual(plan["step_cap"], 4)
        self.assertEqual(plan["steps"], 4)
        self.assertLessEqual(plan["steps"], 4)
        self.assertEqual(plan["attempts"], 2)
        self.assertLessEqual(plan["attempts"], 2)
        passes = plan["evidence"].get("fallback_passes", [])
        self.assertEqual(len(passes), 1)
        self.assertEqual(passes[0]["strategy"], "keyword-operator")
        self.assertEqual(passes[0]["steps"], 1)
        report = self.run_task_direct(repo, task, level="MAX")
        self.assertEqual(report["status"], "planner_failed", report.get("error"))
        planner = report["planner"]
        self.assertEqual(planner["step_budget"], 80)
        self.assertEqual(planner["step_cap"], 4)
        self.assertEqual(planner["retry_budget"], 5)
        self.assertEqual(planner["steps"], 4)
        self.assertLessEqual(planner["steps"], 4)
        self.assertEqual(planner["attempts"], 2)
        self.assertLessEqual(planner["attempts"], 2)
        self.assertEqual(len(planner["evidence"].get("fallback_passes", [])), 1)
        self.assertEqual(planner["steps"], planner["step_cap"])
        self.assertEqual(report["changed_files"], [])
        rows = dict(theme.step_rows(report))
        self.assertIn("step cap=4", rows["plan"])
        rendered = theme.render_task_report(report, level="MAX", color=False, width=80)
        self.assertIn("steps: 4", rendered)
        self.assertIn("step cap: 4", rendered)
        self.assertNotIn("steps: 21", rendered)
        self.assertNotIn("attempts: 6", rendered)

    def test_round93_three_step_plan_stays_three_not_four(self):
        repo = self.make_repo(
            calc=_THREE_STEP_CALC, test=_THREE_STEP_TEST, name="r93-three-step-repo",
        )
        task = "Fix calc.ratio so the tests pass."
        command = ["python3", "-B", "-m", "unittest", "-q"]
        plan = native_planner.plan(
            repo, task, step_budget=8, retry_budget=1, test_command=command,
        )
        self.assertEqual(plan["status"], "planned", plan.get("summary"))
        self.assertEqual(plan["strategy"], "example-repair")
        self.assertEqual(plan["steps"], 3)
        self.assertEqual(plan["step_budget"], 8)
        self.assertEqual(plan["step_cap"], 4)
        self.assertEqual(plan["evidence"]["expression"], "a // b")
        report = self.run_task_direct(repo, task, level="Smart")
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        planner = report["planner"]
        self.assertEqual(planner["steps"], 3)
        self.assertEqual(planner["step_cap"], 4)
        self.assertEqual(planner["step_budget"], 8)
        self.assertEqual(report["changed_files"], ["calc.py"])
        rendered = theme.render_task_report(report, level="Smart", color=False, width=80)
        self.assertIn("steps: 3", rendered)
        self.assertIn("step cap: 4", rendered)
        self.assertNotIn("steps: 4", rendered)

    def test_round93_retry_inside_cap_still_records_and_succeeds(self):
        repo = self.make_repo(
            calc="def gap(a, b):\n    return 0\n",
            test=(
                "import unittest\nfrom calc import gap\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_gap(self):\n"
                "        self.assertEqual(gap(0, 0), 0)\n"
            ),
            name="r93-retry-inside-repo",
        )
        result = native_planner.plan(
            repo, "Make gap return the absolute difference of a and b.",
            step_budget=40, retry_budget=2,
            test_command=["python3", "-B", "-m", "unittest", "-q"],
        )
        self.assertEqual(result["status"], "planned", result.get("summary"))
        self.assertEqual(result["strategy"], "keyword-absolute-difference")
        self.assertEqual(result["steps"], 1)
        self.assertLessEqual(result["steps"], 4)
        self.assertEqual(result["step_cap"], 4)
        self.assertEqual(result["attempts"], 3)
        passes = result["evidence"]["fallback_passes"]
        self.assertEqual(
            [item["strategy"] for item in passes],
            ["keyword-operator", "keyword-absolute-difference"],
        )
        self.assertEqual([item["pass"] for item in passes], [1, 2])
        self.assertEqual([item["steps"] for item in passes], [0, 1])

    def test_round93_symbol_graph_cache_parses_once_and_honors_stat_key(self):
        base, test_file = _r93_graph_fixture(self.root, "r93-graph-cache")
        real_parse = ast.parse
        calls = []

        def counting_parse(*args, **kwargs):
            filename = kwargs.get("filename")
            if filename is None and len(args) > 1:
                filename = args[1]
            calls.append(filename or "<unknown>")
            return real_parse(*args, **kwargs)

        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            graph = symbol_graph.build(base)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls, ["test_alpha.py", "<embedded>"])
        self.assertEqual(graph.pairs, [("alpha", "one")])
        self.assertEqual(
            graph.who_calls("alpha", "one"),
            ["tests.test_alpha.T.test_plain"],
        )
        self.assertEqual(graph.who_calls("alpha", "two"), [])

        calls.clear()
        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            warm = symbol_graph.build(base)
        self.assertEqual(calls, [])
        self.assertEqual(warm.pairs, graph.pairs)
        self.assertEqual(warm.edges(), graph.edges())

        info = test_file.stat()
        os.utime(test_file, ns=(info.st_atime_ns, info.st_mtime_ns + 1_000_000))
        calls.clear()
        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            after_mtime = symbol_graph.build(base)
        self.assertEqual(len(calls), 2)
        self.assertEqual(after_mtime.pairs, [("alpha", "one")])

        test_file.write_text(
            test_file.read_text(encoding="utf-8")
            + "    def test_new_plain(self):\n        self.assertEqual(alpha.two(), 2)\n",
            encoding="utf-8",
        )
        calls.clear()
        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            changed = symbol_graph.build(base)
        self.assertEqual(len(calls), 2)
        self.assertEqual(changed.pairs, [("alpha", "one"), ("alpha", "two")])
        self.assertIn(
            "tests.test_alpha.T.test_new_plain",
            changed.who_calls("alpha", "two"),
        )

    def test_round93_symbol_graph_documents_and_pins_nested_lambda_limit(self):
        doc = symbol_graph.__doc__ or ""
        for token in ("mtime_ns", "size", "cache", "nested", "lambda", "false negative"):
            self.assertIn(token, doc)
        self.assertNotIn("This module never parses Python source", doc)
        base, _test_file = _r93_graph_fixture(self.root, "r93-graph-limit")
        graph = symbol_graph.build(base)
        self.assertEqual(graph.pairs, [("alpha", "one")])
        self.assertFalse(graph.has_pair("alpha", "two"))
        self.assertEqual(graph.who_calls("alpha", "two"), [])
        self.assertEqual(graph.caller_pairs("alpha", "two"), [])
        sites = gap_discovery.test_call_sites(base)
        nested_callers = {
            site["test_id"] for site in sites
            if site["module"] == "alpha" and site["name"] == "two"
        }
        self.assertIn("tests.test_alpha.T.test_nested", nested_callers)
        self.assertIn("tests.test_alpha.T.test_lambda", nested_callers)
        self.assertNotIn(("alpha", "two"), gap_discovery.called_functions(base))

    def test_round93_plain_test_names_record_no_skill(self):
        test_names = (
            "test.py", "tests.py", "pkg/tests.py", "foo_tests.py", "TestFoo.py",
            "pkg/testing.py", "pkg/testdata/x.py", "test_calc.py", "pkg/tests/a.py",
            "pkg/tests.py", "foo_test.py", "conftest.py", "web/app.test.js",
            "spec/thing.spec.ts", "src/foo_spec.py",
        )
        for name in test_names:
            with self.subTest(name=name):
                self.assertTrue(skills.is_test_file(name))
                report = {"changed_files": [name], "status": "passed_unverified"}
                self.assertEqual(skills.changed_source_files(report), [])
                self.assertEqual(skills.skills_for_report(report), [])
                self.assertEqual(skills.skill_names_for_report(report), [])
                library = skills.SkillLibrary()
                self.assertEqual(library.record(report), [])
                self.assertEqual(library.skills, [])
        mixed = {"changed_files": ["test.py", "pkg/testing.py", "calc.py", "TestFoo.py"]}
        self.assertEqual(skills.changed_source_files(mixed), ["calc.py"])
        self.assertEqual(
            [item["id"] for item in skills.skills_for_report(mixed)],
            ["source-change:calc.py"],
        )

    def test_round93_real_source_names_record_one_skill(self):
        source_names = (
            ("calc.py", "python"), ("pkg/calc.py", "python"), ("app.js", "javascript"),
            ("src/util.ts", "typescript"), ("contest.py", "python"),
            ("latest.py", "python"), ("attest.py", "python"),
        )
        for name, language in source_names:
            with self.subTest(name=name):
                self.assertFalse(skills.is_test_file(name))
                report = {"changed_files": [name], "status": "passed_unverified"}
                self.assertEqual(skills.changed_source_files(report), [name])
                recorded = skills.skills_for_report(report)
                self.assertEqual(len(recorded), 1)
                self.assertEqual(recorded[0]["id"], "source-change:" + name)
                self.assertEqual(recorded[0]["file"], name)
                self.assertEqual(recorded[0]["language"], language)
                library = skills.SkillLibrary()
                self.assertEqual(library.record(report), recorded)
                self.assertEqual(len(library.skills), 1)
