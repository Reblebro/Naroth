"""Round 92 smart-layer tests: symbol graph, skills, and capped plans."""
from __future__ import annotations

import ast
import importlib
import json
from pathlib import Path
import sys
from unittest import mock

from naroth_cli import gap_discovery, native_planner, selfdev, skills, symbol_graph, theme
from tests.cli_memory_fixtures import NAROTH_DIR
from tests.cli_phase2_round93_tests import R93Mixin

_GAP_MODULE = (
    "import sys\n\n"
    "def add_numbers(a, b):\n"
    "    return a + b\n\n"
    "def _secret_helper(x):\n"
    "    return x + 1\n\n"
    "def announce(message):\n"
    "    print(message)\n"
)
_GAP_PLACEHOLDER = (
    "import unittest\n\nclass T(unittest.TestCase):\n"
    "    def test_small(self):\n        self.assertTrue(True)\n"
)


class R92Mixin(R93Mixin):
    def test_round92_symbol_graph_answers_three_real_pairs(self):
        graph = symbol_graph.build(NAROTH_DIR)
        self.assertGreaterEqual(len(graph.pairs), 150)
        self.assertGreater(len(graph.edges()), len(graph.pairs))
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
        for pair, callers in expected.items():
            with self.subTest(pair=pair):
                self.assertTrue(graph.has_pair(*pair))
                self.assertEqual(graph.who_calls(*pair), callers)
                self.assertEqual(
                    graph.caller_pairs(*pair),
                    [("tests.test_naroth_cli.NarothCliTests", caller.rsplit(".", 1)[1])
                     for caller in callers],
                )
                for caller in callers:
                    self.assertIn(pair, graph.calls_from(caller))
        self.assertEqual(sum(1 for target in graph.pairs
                             if graph.who_calls(*target)), len(graph.pairs))

    def test_round92_symbol_graph_reads_probe_data_without_reparse(self):
        base = self.root / "r92-graph-fixture"
        base.mkdir()
        called = {("alpha", "one"), ("beta", "two")}
        sites = [
            {"module": "alpha", "name": "one",
             "test_id": "tests.test_b.T.test_one"},
            {"module": "alpha", "name": "one",
             "test_id": "tests.test_a.T.test_one"},
            {"module": "alpha", "name": "one",
             "test_id": "tests.test_a.T.test_one"},
            {"module": "other", "name": "three",
             "test_id": "tests.test_c.T.test_three"},
            "not-a-dict",
            {"module": None, "name": "x", "test_id": "tests.x"},
        ]

        def boom(*args, **kwargs):
            raise AssertionError("probe data should not be recomputed")

        with mock.patch.object(gap_discovery, "called_functions", side_effect=boom), \
                mock.patch.object(gap_discovery, "test_call_sites", side_effect=boom):
            graph = symbol_graph.build(base, called_pairs=called, call_sites=sites)
        self.assertEqual(graph.pairs, [("alpha", "one"), ("beta", "two")])
        self.assertEqual(
            graph.who_calls("alpha", "one"),
            ["tests.test_a.T.test_one", "tests.test_b.T.test_one"],
        )
        self.assertEqual(graph.who_calls("beta", "two"), [])
        self.assertEqual(graph.who_calls("other", "three"), [])
        self.assertEqual(
            graph.caller_pairs("alpha", "one"),
            [("tests.test_a.T", "test_one"), ("tests.test_b.T", "test_one")],
        )
        self.assertEqual(
            graph.calls_from("tests.test_a.T.test_one"),
            [("alpha", "one")],
        )
        self.assertEqual(graph.calls_from("tests.test_b.T.test_one"), [("alpha", "one")])

        with mock.patch.object(
            gap_discovery, "called_functions", return_value=called,
        ) as called_mock, mock.patch.object(
            gap_discovery, "test_call_sites", return_value=sites[:2],
        ) as sites_mock:
            built = symbol_graph.build(base)
        self.assertEqual(called_mock.call_count, 0)
        self.assertEqual(sites_mock.call_count, 0)
        self.assertEqual(built.pairs, [])
        self.assertEqual(built.who_calls("alpha", "one"), [])
        explicit = symbol_graph.build(base, called_pairs=called, call_sites=sites[:2])
        self.assertEqual(called_mock.call_count, 0)
        self.assertEqual(sites_mock.call_count, 0)
        self.assertEqual(
            explicit.who_calls("alpha", "one"),
            ["tests.test_a.T.test_one", "tests.test_b.T.test_one"],
        )
        self.assertEqual(symbol_graph.who_calls(base, "alpha", "one"), [])

    def test_round92_symbol_graph_handles_bad_data_and_missing_pairs(self):
        graph = symbol_graph.SymbolGraph(
            [
                ("m", "f"), ("m", "f"), ("", "f"), ("m", None),
                ("n", "g"), ("bad",),
            ],
            [
                (("m", "f"), "tests.test_m.T.test_f"),
                (("m", "f"), "solo"),
                (("missing", "fn"), "tests.test_x.T.test_x"),
                (("m", "f"), ""),
                ("bad", "x"),
                (("m", "f"), "tests.test_m.T.test_f"),
            ],
        )
        self.assertEqual(graph.pairs, [("m", "f"), ("n", "g")])
        self.assertEqual(
            graph.who_calls("m", "f"), ["solo", "tests.test_m.T.test_f"],
        )
        self.assertEqual(
            graph.caller_pairs("m", "f"), [("tests.test_m.T", "test_f")],
        )
        self.assertEqual(graph.who_calls("missing", "fn"), [])
        self.assertEqual(graph.who_calls(None, "f"), [])
        rebuilt = symbol_graph.SymbolGraph(
            graph.pairs,
            [(('m', 'f'), caller) for caller in graph.who_calls('m', 'f')],
        )
        self.assertEqual(
            rebuilt.who_calls("m", "f"), ["solo", "tests.test_m.T.test_f"],
        )
        self.assertTrue(graph.has_pair("m", "f"))
        self.assertFalse(graph.has_pair("m", "x"))
        self.assertEqual(
            graph.edges(),
            [("m", "f", "solo"), ("m", "f", "tests.test_m.T.test_f")],
        )

    def test_round92_skills_same_run_gives_same_list_twice(self):
        report = {
            "status": "passed_unverified",
            "changed_files": ["pkg/zeta.py", "alpha.py", "pkg/zeta.py"],
            "run_id": "r92-one",
        }
        first = skills.skills_for_report(report)
        second = skills.skills_for_report(dict(report))
        reordered = skills.skills_for_report(
            dict(report, changed_files=["alpha.py", "pkg/zeta.py"])
        )
        self.assertEqual(first, second)
        self.assertEqual(first, reordered)
        self.assertEqual([item["file"] for item in first], ["alpha.py", "pkg/zeta.py"])
        self.assertEqual(
            [item["id"] for item in first],
            ["source-change:alpha.py", "source-change:pkg/zeta.py"],
        )
        self.assertEqual(
            [item["language"] for item in first], ["python", "python"],
        )
        self.assertTrue(all(item["kind"] == "source-change" for item in first))
        self.assertTrue(all(item["evidence"] == "source-changed" for item in first))
        self.assertEqual(
            skills.skill_names_for_report(report),
            ["source-change:alpha.py", "source-change:pkg/zeta.py"],
        )
        library = skills.SkillLibrary()
        self.assertEqual(library.record(report), first)
        self.assertEqual(library.record(report), first)
        self.assertEqual(library.skills, first)
        self.assertEqual(skills.record_run(report), first)

    def test_round92_skills_test_only_change_records_no_skill(self):
        test_only_reports = (
            {"changed_files": ["tests/test_x.py"]},
            {"changed_files": ["test_calc.py", "pkg/tests/helper.py"]},
            {"changed_files": ["web/app.test.js", "spec/thing.spec.ts"]},
            {"changed_files": ["calc.py"], "test_only": True},
            {"changed_files": ["calc.py"], "planner": {"kind": "test-run"}},
            {"changed_files": []},
            {"changed_files": "calc.py"},
            {},
        )
        for report in test_only_reports:
            with self.subTest(report=report):
                self.assertEqual(skills.skills_for_report(report), [])
                self.assertEqual(skills.changed_source_files(report), [])
                library = skills.SkillLibrary()
                self.assertEqual(library.record(report), [])
                self.assertEqual(library.skills, [])
        path = self.root / "r92-skills-test-only" / "skills.json"
        library = skills.SkillLibrary(path)
        self.assertEqual(library.record(test_only_reports[0]), [])
        self.assertEqual(library.skills, [])
        self.assertFalse(path.exists())

    def test_round92_skills_mixed_changes_keep_only_source_files(self):
        report = {
            "changed_files": [
                "calc.py", "test_calc.py", "tests/__init__.py", "tests/helper.py",
                "README.md", "web/app.js", "src/component.test.js",
                "src/util.ts", "../escape.py", "/abs.py", "calc.py", "notes.txt",
            ],
        }
        self.assertTrue(skills.is_test_file("test_calc.py"))
        self.assertTrue(skills.is_test_file("pkg/tests/anything.py"))
        self.assertTrue(skills.is_test_file("src/component.test.js"))
        self.assertFalse(skills.is_test_file("contest.py"))
        self.assertFalse(skills.is_test_file("calc.py"))
        self.assertEqual(
            skills.changed_source_files(report),
            ["calc.py", "src/util.ts", "web/app.js"],
        )
        recorded = skills.SkillLibrary().record(report)
        self.assertEqual(
            [(item["file"], item["language"]) for item in recorded],
            [("calc.py", "python"), ("src/util.ts", "typescript"),
             ("web/app.js", "javascript")],
        )

    def test_round92_skills_library_persists_sorted_and_owner_only(self):
        path = self.root / "r92-skills-home" / "nested" / "skills.json"
        library = skills.SkillLibrary(path)
        report = {"changed_files": ["pkg/b.py", "a.py"]}
        recorded = library.record(report)
        self.assertEqual([item["file"] for item in recorded], ["a.py", "pkg/b.py"])
        self.assertTrue(path.is_file())
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(saved["version"], 1)
        self.assertEqual([item["file"] for item in saved["skills"]], ["a.py", "pkg/b.py"])
        before = path.read_bytes()
        self.assertEqual(library.record(report), recorded)
        self.assertEqual(path.read_bytes(), before)
        loaded = skills.SkillLibrary(path)
        self.assertEqual(loaded.skills, recorded)
        self.assertEqual(loaded.record({"changed_files": ["tests/test_x.py"]}), [])
        self.assertEqual(path.read_bytes(), before)

        corrupt = self.root / "r92-skills-corrupt.json"
        corrupt.write_text("{not json\n", encoding="utf-8")
        empty = skills.SkillLibrary(corrupt)
        self.assertEqual(empty.skills, [])
        self.assertEqual(empty.record({"changed_files": ["calc.py"]})[0]["file"], "calc.py")

    def test_round92_new_modules_use_only_stdlib_and_no_network(self):
        forbidden = {
            "socket", "urllib", "http", "requests", "httpx", "ollama",
            "openai", "subprocess", "asyncio", "ftplib", "smtplib",
        }
        allowed = set(sys.stdlib_module_names)
        for name in ("symbol_graph", "skills"):
            with self.subTest(module=name):
                module = importlib.import_module("naroth_cli." + name)
                source = Path(module.__file__).read_text(encoding="utf-8")
                tree = ast.parse(source)
                imported = set()
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        imported.update(
                            alias.name.split(".", 1)[0].lower()
                            for alias in node.names
                        )
                    elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                        imported.add(node.module.split(".", 1)[0].lower())
                self.assertFalse(imported & forbidden, sorted(imported & forbidden))
                self.assertTrue(imported <= allowed, sorted(imported - allowed))
                lowered = source.lower()
                for token in ("urllib", "socket", "requests", "ollama", "http.client"):
                    self.assertNotIn(token, lowered)

    def test_round92_multi_step_plan_caps_longer_plan_to_four_and_prints_cap(self):
        steps = [f"step {number}" for number in range(1, 8)]
        plan = native_planner.build_multi_step_plan(
            steps, step_budget=8, goal="seven-step task",
        )
        self.assertEqual(plan["step_cap"], 4)
        self.assertEqual(plan["chain_cap"], 4)
        self.assertEqual(plan["requested_steps"], 7)
        self.assertEqual(plan["step_count"], 4)
        self.assertEqual(plan["steps"], ["step 1", "step 2", "step 3", "step 4"])
        self.assertEqual(plan["cut_steps"], 3)
        self.assertTrue(plan["capped"])
        self.assertEqual(
            plan["note"],
            "plan capped at 4 step(s): min(step_budget=8, chain cap=4); "
            "cut 3 longer step(s)",
        )
        text = native_planner.format_multi_step_plan(plan)
        self.assertEqual(
            text,
            "plan: 4 of 7 step(s) shown\n"
            "cap: plan capped at 4 step(s): min(step_budget=8, chain cap=4); "
            "cut 3 longer step(s)\n"
            "  1. step 1\n"
            "  2. step 2\n"
            "  3. step 3\n"
            "  4. step 4\n",
        )
        self.assertIn("capped at 4", text)
        self.assertIn("cut 3", text)
        self.assertNotIn("step 5", text)
        self.assertEqual(text, native_planner.format_multi_step_plan(dict(plan)))

    def test_round92_multi_step_plan_respects_smaller_step_budget(self):
        steps = [f"step {number}" for number in range(1, 9)]
        for budget, expected_cap in ((1, 1), (2, 2), (4, 4), (8, 4), (80, 4)):
            with self.subTest(step_budget=budget):
                plan = native_planner.build_multi_step_plan(steps, step_budget=budget)
                self.assertEqual(plan["step_cap"], expected_cap)
                self.assertEqual(
                    plan["note"].split(":", 1)[0],
                    f"plan capped at {expected_cap} step(s)",
                )
                self.assertIn(f"step_budget={budget}", plan["note"])
                self.assertEqual(len(plan["steps"]), expected_cap)
                self.assertEqual(plan["cut_steps"], 8 - expected_cap)
                self.assertTrue(plan["capped"])
        short = native_planner.build_multi_step_plan(
            ["one", "two", "three"], step_budget=8,
        )
        self.assertEqual(short["step_cap"], 4)
        self.assertEqual(short["step_count"], 3)
        self.assertEqual(short["requested_steps"], 3)
        self.assertEqual(short["cut_steps"], 0)
        self.assertFalse(short["capped"])
        self.assertIn("no steps cut", short["note"])
        text = native_planner.format_multi_step_plan(short)
        self.assertTrue(text.startswith("plan: 3 of 3 step(s) shown\n"))
        self.assertIn("chain cap=4); no steps cut", text)
        empty = native_planner.build_multi_step_plan(None, step_budget=8)
        self.assertEqual(empty["step_count"], 0)
        self.assertIn("(no steps)", native_planner.format_multi_step_plan(empty))

    def test_round92_native_plan_report_shows_step_cap(self):
        repo = self.make_repo(name="r92-plan-cap")
        report = self.run_task_direct(repo, "Fix add() so 2 + 3 = 5.")
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["planner"]["strategy"], "example-repair")
        self.assertEqual(report["planner"]["step_budget"], 8)
        self.assertEqual(report["planner"]["step_cap"], 4)
        self.assertEqual(report["planner"]["chain_cap"], 4)
        rows = dict(theme.step_rows(report))
        self.assertIn("step cap=4", rows["plan"])
        rendered = theme.render_task_report(report, level="Smart", color=False, width=80)
        self.assertIn("step cap", rendered)
        self.assertIn("step cap=4", rendered)
        small = native_planner.plan(repo, "Fix add() so 2 + 3 = 5.", step_budget=2)
        self.assertEqual(small["status"], "planned")
        self.assertEqual(small["step_cap"], 2)
        self.assertEqual(small["chain_cap"], 4)
        self.assertLessEqual(small["steps"], 2)
        large = native_planner.plan(repo, "Fix add() so 2 + 3 = 5.", step_budget=40)
        self.assertEqual(large["step_cap"], 4)
        self.assertIn("step cap=4", dict(theme.step_rows(
            {"planner": {"kind": "native-naroth-planner", "step_cap": 4}}
        ))["plan"])

    def test_round92_gap_targets_still_skip_private_display_and_keep_live_probe(self):
        repo = self.root / "r92-gap-safeguard"
        base = repo / "naroth"
        (base / "naroth_cli").mkdir(parents=True)
        (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
        (base / "naroth_cli" / "samplemod.py").write_text(_GAP_MODULE, encoding="utf-8")
        (base / "tests").mkdir()
        (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (base / "tests" / "test_naroth_cli.py").write_text(_GAP_PLACEHOLDER, encoding="utf-8")
        inspect = selfdev._inspect_code(base)
        labels = {
            label.rsplit(".", 1)[1] for label in inspect["untested"]
            if label.startswith("samplemod.py.")
        }
        self.assertTrue({"_secret_helper", "announce", "add_numbers"}.issubset(labels))
        gaps = gap_discovery.scan_untested_functions(inspect, base.parent)
        self.assertEqual([gap["function_name"] for gap in gaps], ["add_numbers"])
        gap = gaps[0]
        self.assertTrue(callable(gap["probe"]))
        still_open, detail = gap["probe"](base)
        self.assertTrue(still_open, detail)
        self.assertIn("does not name add_numbers", detail)
        queue = selfdev.dynamic_gaps(base, self.home)
        self.assertTrue(queue)
        self.assertTrue(all(callable(item.get("probe")) for item in queue))
        dynamic = next(item for item in queue if item.get("function_name") == "add_numbers")
        self.assertTrue(callable(dynamic["probe"]))
        self.assertTrue(dynamic["probe"](base)[0])
