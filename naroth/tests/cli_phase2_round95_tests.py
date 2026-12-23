"""Round 95 tests: cache prune, full call sites, and callers in the plan."""
from __future__ import annotations

import ast
import contextlib
import io
import json
from pathlib import Path
from unittest import mock

from naroth_cli import core, native_planner, runner, selfdev, symbol_graph, theme
from tests.cli_phase2_round96_tests import R96Mixin


def _r95_tree(root, name):
    base = Path(root) / name / "naroth"
    (base / "naroth_cli").mkdir(parents=True)
    (base / "tests").mkdir()
    (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
    (base / "naroth_cli" / "alpha.py").write_text(
        "def one():\n    return 1\n", encoding="utf-8",
    )
    return base


def _r95_test_source():
    return (
        "import unittest\n"
        "from naroth_cli import alpha\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_plain(self):\n"
        "        self.assertEqual(alpha.one(), 1)\n"
        "    def test_ref(self):\n"
        "        fn = alpha.one\n"
        "        self.assertEqual(fn(), 1)\n"
        "    def test_string(self):\n"
        '        text = "from naroth_cli import alpha\\nalpha.one()"\n'
        "        self.assertEqual(len(text), 38)\n"
        "    def test_nested(self):\n"
        "        def inner():\n"
        "            return alpha.one()\n"
        "        self.assertEqual(inner(), 1)\n"
        "    def test_lambda(self):\n"
        "        fn = lambda: alpha.one()\n"
        "        self.assertEqual(fn(), 1)\n"
    )


def _r95_cache_entries(base):
    resolved = Path(base).resolve()
    return [
        key for key in symbol_graph._SCAN_CACHE
        if Path(key[0]).is_relative_to(resolved)
    ]


def _r95_counting_parse():
    real_parse = ast.parse
    calls = []

    def counting_parse(*args, **kwargs):
        calls.append(kwargs.get("filename") or (args[1] if len(args) > 1 else "?"))
        return real_parse(*args, **kwargs)

    return calls, counting_parse


class R95Mixin(R96Mixin):
    def test_round95_symbol_graph_cache_prunes_deleted_and_renamed_files(self):
        base = _r95_tree(self.root, "r95-prune")
        other = _r95_tree(self.root, "r95-other")
        source = _r95_test_source()
        (base / "tests" / "test_a.py").write_text(source, encoding="utf-8")
        (base / "tests" / "test_b.py").write_text(source, encoding="utf-8")
        (other / "tests" / "test_other.py").write_text(source, encoding="utf-8")
        symbol_graph.build(base)
        symbol_graph.build(other)
        self.assertEqual(len(_r95_cache_entries(base)), 2)
        self.assertEqual(len(_r95_cache_entries(other)), 1)

        (base / "tests" / "test_a.py").unlink()
        (base / "tests" / "test_b.py").unlink()
        deleted = symbol_graph.build(base)
        self.assertEqual(deleted.pairs, [])
        self.assertEqual(deleted.edges(), [])
        self.assertEqual(_r95_cache_entries(base), [])
        self.assertEqual(len(_r95_cache_entries(other)), 1)
        calls, counting_parse = _r95_counting_parse()
        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            symbol_graph.build(base)
        self.assertEqual(calls, [])

        live = base / "tests" / "test_live_00.py"
        live.write_text(source, encoding="utf-8")
        symbol_graph.build(base)
        for number in range(1, 21):
            renamed = base / "tests" / f"test_live_{number:02d}.py"
            live.rename(renamed)
            live = renamed
            graph = symbol_graph.build(base)
            callers = [
                f"tests.test_live_{number:02d}.T.{name}"
                for name in ("test_lambda", "test_nested", "test_plain",
                             "test_ref", "test_string")
            ]
            self.assertEqual(graph.who_calls("alpha", "one"), callers)
            entries = _r95_cache_entries(base)
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0][0], str(live.resolve()))
        calls, counting_parse = _r95_counting_parse()
        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            warm = symbol_graph.build(base)
        self.assertEqual(calls, [])
        self.assertEqual(len(_r95_cache_entries(base)), 1)
        self.assertEqual(len(warm.who_calls("alpha", "one")), 5)

    def test_round95_symbol_graph_warm_build_zero_parses_at_2000_files(self):
        base = _r95_tree(self.root, "r95-2000-files")
        source = (
            "import unittest\n"
            "from naroth_cli import alpha\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_one(self):\n"
            "        self.assertEqual(alpha.one(), 1)\n"
        )
        for number in range(2000):
            (base / "tests" / f"test_m{number:04d}.py").write_text(
                source, encoding="utf-8",
            )
        calls, counting_parse = _r95_counting_parse()
        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            cold = symbol_graph.build(base)
        self.assertEqual(len(calls), 2000)
        self.assertEqual(cold.pairs, [("alpha", "one")])
        self.assertEqual(len(cold.edges()), 2000)
        self.assertEqual(len(_r95_cache_entries(base)), 2000)
        calls.clear()
        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            warm = symbol_graph.build(base)
        self.assertEqual(calls, [])
        self.assertEqual(warm.pairs, cold.pairs)
        self.assertEqual(warm.edges(), cold.edges())
        self.assertEqual(len(_r95_cache_entries(base)), 2000)

    def test_round95_symbol_graph_cached_build_returns_all_five_caller_kinds(self):
        base = _r95_tree(self.root, "r95-five-callers")
        (base / "tests" / "test_a.py").write_text(
            _r95_test_source(), encoding="utf-8",
        )
        five = [
            "tests.test_a.T.test_lambda",
            "tests.test_a.T.test_nested",
            "tests.test_a.T.test_plain",
            "tests.test_a.T.test_ref",
            "tests.test_a.T.test_string",
        ]
        cold = symbol_graph.build(base)
        self.assertEqual(cold.pairs, [("alpha", "one")])
        self.assertEqual(cold.who_calls("alpha", "one"), five)
        self.assertEqual(cold.edges(), [("alpha", "one", caller) for caller in five])
        calls, counting_parse = _r95_counting_parse()
        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            cached = symbol_graph.build(base)
        self.assertEqual(calls, [])
        self.assertEqual(cached.who_calls("alpha", "one"), five)
        self.assertEqual(cached.edges(), cold.edges())
        pairs, sites = symbol_graph.gap_data(base)
        self.assertIn(("alpha", "one"), pairs)
        self.assertEqual(
            {item["test_id"] for item in sites
             if (item["module"], item["name"]) == ("alpha", "one")},
            set(five),
        )
        doc = symbol_graph.__doc__ or ""
        self.assertIn("deleted or renamed away", doc)
        self.assertIn("full call sites", doc)

    def test_round95_self_develop_plan_and_report_show_who_calls_callers(self):
        copy = self._r94_theme_copy(name="r95-selfdev-callers")
        base = copy / "naroth"
        home = self.root / "r95-selfdev-callers-home"
        home.mkdir()
        result = selfdev.self_develop(naroth_dir=base, home=home, level="Smart")
        self.assertEqual(result["status"], "passed_unverified", result.get("error"))
        self.assertEqual(result["gap"], "theme-fg-operator-regression")
        self.assertEqual(result["callers"], ["tests.test_theme_fg.T.test_fg"])
        self.assertEqual(
            symbol_graph.build(base).who_calls("theme", "_fg"),
            ["tests.test_theme_fg.T.test_fg"],
        )
        runs = sorted((copy / ".git" / "naroth-runs").iterdir())
        report = json.loads((runs[-1] / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(
            report["planner"]["callers"], ["tests.test_theme_fg.T.test_fg"],
        )
        self.assertEqual(report["planner"]["step_cap"], 4)
        self.assertLessEqual(report["planner"]["steps"], 4)
        rows = dict(theme.step_rows(report))
        self.assertIn("callers: tests.test_theme_fg.T.test_fg", rows["plan"])
        self.assertIn("step cap=4", rows["plan"])
        rendered = theme.render_task_report(
            report, level=report.get("level") or "Smart", color=False, width=80,
        )
        self.assertIn("tests.test_theme_fg.T.test_fg", rendered)
        self.assertIn("step cap: 4", rendered)
        formatted = selfdev.format_self_develop(result, "Smart")
        self.assertIn("tests.test_theme_fg.T.test_fg", formatted)

    def test_round95_plan_accepts_callers_and_keeps_step_cap(self):
        repo = self.make_repo(name="r95-plan-callers")
        many = [
            "tests.test_calc.CalcTests.test_add",
            "tests.test_calc.CalcTests.test_other",
        ]
        plan = native_planner.plan(
            repo, "Fix add() so 2 + 3 = 5.", step_budget=40, callers=many,
        )
        self.assertEqual(plan["status"], "planned", plan.get("summary"))
        self.assertEqual(plan["callers"], many)
        self.assertEqual(plan["plan"]["callers"], many)
        self.assertEqual(plan["step_cap"], 4)
        self.assertLessEqual(plan["steps"], 4)
        one = ["tests.test_calc.CalcTests.test_add"]
        with mock.patch.object(
            runner, "docker_image_id", side_effect=self.unavailable,
        ), contextlib.redirect_stderr(io.StringIO()):
            report = core.run_task(
                repo, task="Fix add() so 2 + 3 = 5.", level="Smart",
                allow_tests=True, callers=one,
            )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["planner"]["callers"], one)
        self.assertEqual(report["planner"]["step_cap"], 4)
        self.assertLessEqual(report["planner"]["steps"], 4)
        rows = dict(theme.step_rows(report))
        self.assertIn("callers: tests.test_calc.CalcTests.test_add", rows["plan"])
        self.assertIn("step cap=4", rows["plan"])
