"""Round 97 tests: nested-test-tree prune, symlink retarget prune, and all callers."""
from __future__ import annotations

import ast
from pathlib import Path
from unittest import mock

from naroth_cli import gap_discovery, selfdev, symbol_graph
from tests.cli_phase2_round118_tests import R118Mixin as R110Mixin

_TEST_ONE = (
    "import unittest\n"
    "from naroth_cli import alpha\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_one(self):\n"
    "        self.assertEqual(alpha.one(), 1)\n"
)


def _r97_tree(root, name):
    base = Path(root) / name / "naroth"
    (base / "naroth_cli").mkdir(parents=True)
    (base / "tests").mkdir()
    (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
    (base / "naroth_cli" / "alpha.py").write_text(
        "def one():\n    return 1\n\ndef two():\n    return 2\n", encoding="utf-8",
    )
    return base


def _r97_cache_entries(root):
    resolved = Path(root).resolve()
    return [
        key for key in symbol_graph._SCAN_CACHE
        if Path(key[0]).is_relative_to(resolved)
    ]


def _r97_counting_parse():
    real_parse = ast.parse
    calls = []

    def counting_parse(*args, **kwargs):
        calls.append(kwargs.get("filename") or (args[1] if len(args) > 1 else "?"))
        return real_parse(*args, **kwargs)

    return calls, counting_parse


class R97Mixin(R110Mixin):
    def test_round97_nested_tree_below_outer_tests_keeps_live_key_after_outer_scan(self):
        outer = self.root / "r97-nested-below-outer-tests"
        (outer / "naroth_cli").mkdir(parents=True)
        (outer / "tests").mkdir(parents=True)
        (outer / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
        (outer / "naroth_cli" / "alpha.py").write_text(
            "def one():\n    return 1\n", encoding="utf-8",
        )
        inner = outer / "tests" / "inner" / "naroth"
        (inner / "naroth_cli").mkdir(parents=True)
        (inner / "tests").mkdir(parents=True)
        (inner / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
        (inner / "naroth_cli" / "alpha.py").write_text(
            "def one():\n    return 1\n", encoding="utf-8",
        )
        inner_test = inner / "tests" / "test_inner.py"
        inner_test.write_text(_TEST_ONE, encoding="utf-8")
        (outer / "tests" / "test_outer.py").write_text(_TEST_ONE, encoding="utf-8")
        inner_caller = "tests.test_inner.T.test_one"
        outer_caller = "tests.test_outer.T.test_one"

        inner_graph = symbol_graph.build(inner)
        self.assertEqual(inner_graph.who_calls("alpha", "one"), [inner_caller])
        self.assertEqual(len(_r97_cache_entries(inner)), 1)

        outer_graph = symbol_graph.build(outer)
        self.assertEqual(outer_graph.who_calls("alpha", "one"), [outer_caller])
        self.assertEqual(len(outer_graph.edges()), 1)

        entries = _r97_cache_entries(inner)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0][0], str(inner_test.resolve()))

        calls, counting_parse = _r97_counting_parse()
        with mock.patch.object(ast, "parse", side_effect=counting_parse):
            warm = symbol_graph.build(inner)
        self.assertEqual(calls, [])
        self.assertEqual(warm.who_calls("alpha", "one"), [inner_caller])
        self.assertEqual(len(_r97_cache_entries(inner)), 1)

    def test_round97_symbol_graph_retargeted_symlink_drops_old_external_key(self):
        root = self.root / "r97-symlink-retarget"
        external_a = root / "external-a"
        external_b = root / "external-b"
        external_a.mkdir(parents=True)
        external_b.mkdir(parents=True)
        base = root / "naroth"
        (base / "naroth_cli").mkdir(parents=True)
        (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
        (base / "naroth_cli" / "alpha.py").write_text(
            "def one():\n    return 1\n\ndef two():\n    return 2\n",
            encoding="utf-8",
        )
        test_a = external_a / "test_a.py"
        test_a.write_text(_TEST_ONE, encoding="utf-8")
        test_b = external_b / "test_b.py"
        test_b.write_text(
            "import unittest\n"
            "from naroth_cli import alpha\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_two(self):\n"
            "        self.assertEqual(alpha.two(), 2)\n",
            encoding="utf-8",
        )
        (base / "tests").symlink_to(external_a, target_is_directory=True)

        first = symbol_graph.build(base)
        self.assertEqual(first.pairs, [("alpha", "one")])
        self.assertEqual(first.who_calls("alpha", "one"), ["tests.test_a.T.test_one"])
        self.assertEqual(len(_r97_cache_entries(external_a)), 1)

        (base / "tests").unlink()
        (base / "tests").symlink_to(external_b, target_is_directory=True)
        second = symbol_graph.build(base)
        self.assertEqual(second.pairs, [("alpha", "two")])
        self.assertEqual(second.who_calls("alpha", "two"), ["tests.test_b.T.test_two"])
        self.assertEqual(_r97_cache_entries(external_a), [])
        self.assertFalse(any(
            key[0] == str(test_a.resolve()) for key in symbol_graph._SCAN_CACHE
        ))
        b_entries = _r97_cache_entries(external_b)
        self.assertEqual(len(b_entries), 1)
        self.assertEqual(b_entries[0][0], str(test_b.resolve()))

    def test_round97_call_count_gate_runs_every_caller_and_names_all(self):
        base = _r97_tree(self.root, "r97-gate-every-caller")
        (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (base / "tests" / "test_first.py").write_text(
            _TEST_ONE, encoding="utf-8",
        )
        (base / "tests" / "test_second.py").write_text(
            "import unittest\n"
            "from naroth_cli import alpha\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_second(self):\n"
            "        self.assertEqual(alpha.one(), 1)\n"
            "        self.assertEqual(alpha.one(), 1)\n",
            encoding="utf-8",
        )
        (base / "tests" / "test_fail.py").write_text(
            "import unittest\n"
            "from naroth_cli import alpha\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_fail(self):\n"
            "        self.assertEqual(alpha.one(), 2)\n",
            encoding="utf-8",
        )
        (base / "tests" / "test_no_call.py").write_text(
            "import unittest\n"
            "from naroth_cli import alpha\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_no_call(self):\n"
            "        self.assertIs(alpha.one, alpha.one)\n",
            encoding="utf-8",
        )
        first = "tests.test_first.T.test_one"
        failing = "tests.test_fail.T.test_fail"
        no_call = "tests.test_no_call.T.test_no_call"
        second = "tests.test_second.T.test_second"
        callers = [first, failing, no_call, second]
        real_targets = gap_discovery._run_unittest_targets
        seen = []

        def recording_targets(base_arg, targets):
            seen.append(list(targets))
            return real_targets(base_arg, targets)

        with mock.patch.object(
            gap_discovery, "_run_unittest_targets", side_effect=recording_targets,
        ):
            still_open, detail = selfdev._call_count_gate(
                base, callers, ("alpha", "one"),
            )
        self.assertFalse(still_open, detail)
        self.assertEqual(seen, [[first], [failing], [no_call], [second]])
        self.assertIn(first, detail)
        self.assertIn(failing, detail)
        self.assertIn(no_call, detail)
        self.assertIn(second, detail)
        self.assertIn("passes with 1 counted call", detail)
        self.assertIn("passes with 2 counted calls", detail)
        self.assertIn("ignored: did not pass", detail)
        self.assertIn("ignored: the call-count wrapper saw no call", detail)
        self.assertNotIn("not reached", detail)

    def test_round97_call_count_gate_names_not_reached_after_hard_error(self):
        base = _r97_tree(self.root, "r97-gate-hard-error")
        callers = [
            "tests.test_a.T.test_a",
            "tests.test_b.T.test_b",
            "tests.test_c.T.test_c",
        ]
        with mock.patch.object(
            gap_discovery, "_run_unittest_targets",
            side_effect=RuntimeError("hard boom"),
        ):
            still_open, detail = selfdev._call_count_gate(
                base, callers, ("alpha", "one"),
            )
        self.assertTrue(still_open, detail)
        self.assertIn(callers[0], detail)
        self.assertIn("ignored: hard error: hard boom", detail)
        for caller in callers[1:]:
            self.assertIn(caller, detail)
            self.assertIn(caller + " not reached", detail)
        self.assertIn("hard error stopped the call-count run", detail)
        self.assertNotIn("ignored", detail.split(callers[1], 1)[1])

    def test_round97_call_count_gate_runs_after_pass_and_keeps_open_without_pass(self):
        base = _r97_tree(self.root, "r97-gate-honesty")
        (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (base / "tests" / "test_pass.py").write_text(
            _TEST_ONE, encoding="utf-8",
        )
        (base / "tests" / "test_no_call.py").write_text(
            "import unittest\n"
            "from naroth_cli import alpha\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_no_call(self):\n"
            "        self.assertIs(alpha.one, alpha.one)\n",
            encoding="utf-8",
        )
        failing = "tests.test_fail.T.test_fail"
        no_call = "tests.test_no_call.T.test_no_call"
        passing = "tests.test_pass.T.test_one"

        still_open, detail = selfdev._call_count_gate(
            base, [failing, no_call], ("alpha", "one"),
        )
        self.assertTrue(still_open, detail)
        self.assertIn(failing, detail)
        self.assertIn(no_call, detail)
        self.assertIn("did not pass", detail)
        self.assertIn("saw no call", detail)
        self.assertNotIn(passing, detail)

        still_open, detail = selfdev._call_count_gate(
            base, [passing, no_call, failing], ("alpha", "one"),
        )
        self.assertFalse(still_open, detail)
        self.assertIn(passing, detail)
        self.assertIn("passes with 1 counted call", detail)
        self.assertIn(no_call, detail)
        self.assertIn("saw no call", detail)
        self.assertIn(failing, detail)
        self.assertIn("did not pass", detail)
        self.assertNotIn("not reached", detail)

    def test_round97_symbol_graph_docstring_names_prune_rules_and_limit(self):
        doc = symbol_graph.__doc__ or ""
        for token in (
            "direct-child ownership",
            "parent directory is that scan root",
            "deeper nested tree with its own root",
            "last resolved ``tests`` root",
            "old resolved root",
            "retargeted",
            "``who_calls`` returns ``[]``",
            "reference-only",
            "embedded-string-only",
        ):
            self.assertIn(token, doc)
