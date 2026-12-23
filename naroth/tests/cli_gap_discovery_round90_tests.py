"""Round 90 runtime trace confirmation for the untested-function probe."""
from __future__ import annotations

from unittest import mock

from naroth_cli import gap_discovery, selfdev
from tests.cli_gap_discovery_round91_tests import R91Mixin

_BROKEN_MODULE = (
    "def add_numbers(a, b):\n"
    "    raise RuntimeError('still broken')\n"
)
_WORKING_MODULE = (
    "def add_numbers(a, b):\n"
    "    return a + b\n"
)
_PLACEHOLDER = (
    "import unittest\n\nclass T(unittest.TestCase):\n"
    "    def test_small(self):\n        self.assertTrue(True)\n"
)


class R90Mixin(R91Mixin):
    def _r90_write_fixture(self, name, module_source, test_source):
        repo = self.root / name
        base = repo / "naroth"
        (base / "naroth_cli").mkdir(parents=True)
        (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
        (base / "naroth_cli" / "samplemod.py").write_text(module_source, encoding="utf-8")
        (base / "tests").mkdir()
        (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (base / "tests" / "test_naroth_cli.py").write_text(test_source, encoding="utf-8")
        return base

    def _r90_gap(self, base):
        inspect = selfdev._inspect_code(base)
        self.assertIn("samplemod.py.add_numbers", inspect["untested"])
        gaps = gap_discovery.scan_untested_functions(inspect, base.parent)
        return next(gap for gap in gaps if gap["function_name"] == "add_numbers")

    def _r90_assert_dead_shape_open(self, name, test_source):
        base = self._r90_write_fixture(name, _BROKEN_MODULE, _PLACEHOLDER)
        gap = self._r90_gap(base)
        (base / "tests" / "test_naroth_cli.py").write_text(test_source, encoding="utf-8")
        inspect = selfdev._inspect_code(base)
        self.assertIn("samplemod.py.add_numbers", inspect["untested"])
        still_open, detail = gap["probe"](base)
        self.assertTrue(still_open, detail)
        self.assertIn("does not name", detail)

    def test_round90_call_after_return_keeps_gap_open(self):
        self._r90_assert_dead_shape_open(
            "r90-after-return",
            "import unittest\n"
            "from naroth_cli.samplemod import add_numbers\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_after_return(self):\n"
            "        return\n"
            "        add_numbers(2, 3)\n",
        )

    def test_round90_call_after_raise_keeps_gap_open(self):
        self._r90_assert_dead_shape_open(
            "r90-after-raise",
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_after_raise(self):\n"
            "        try:\n"
            "            raise RuntimeError('boom')\n"
            "            samplemod.add_numbers(2, 3)\n"
            "        except RuntimeError:\n"
            "            pass\n",
        )

    def test_round90_call_after_break_keeps_gap_open(self):
        self._r90_assert_dead_shape_open(
            "r90-after-break",
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_after_break(self):\n"
            "        for _ in range(3):\n"
            "            break\n"
            "            samplemod.add_numbers(2, 3)\n"
            "        self.assertTrue(True)\n",
        )

    def test_round90_top_level_reassignment_keeps_gap_open(self):
        self._r90_assert_dead_shape_open(
            "r90-top-level",
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class Fake:\n"
            "    def add_numbers(self, a, b):\n"
            "        return a + b\n\n"
            "samplemod = Fake()\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_reassigned(self):\n"
            "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n",
        )

    def test_round90_local_shadow_of_self_module_keeps_gap_open(self):
        self._r90_assert_dead_shape_open(
            "r90-self-shadow",
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class Fake:\n"
            "    def add_numbers(self, a, b):\n"
            "        return a + b\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_local_shadow(self):\n"
            "        samplemod = Fake()\n"
            "        self.samplemod = samplemod\n"
            "        self.assertEqual(self.samplemod.add_numbers(2, 3), 5)\n",
        )

    def test_round90_unexecuted_loop_call_keeps_gap_open(self):
        base = self._r90_write_fixture("r90-loop", _BROKEN_MODULE, _PLACEHOLDER)
        gap = self._r90_gap(base)
        (base / "tests" / "test_naroth_cli.py").write_text(
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_unexecuted_loop(self):\n"
            "        for _ in range(0):\n"
            "            samplemod.add_numbers(2, 3)\n"
            "        self.assertTrue(True)\n",
            encoding="utf-8",
        )
        still_open, detail = gap["probe"](base)
        self.assertTrue(still_open, detail)
        self.assertIn("call-count wrapper saw no call", detail)

    def test_round90_count_failure_keeps_gap_open(self):
        base = self._r90_write_fixture("r90-count-fail", _WORKING_MODULE, _PLACEHOLDER)
        gap = self._r90_gap(base)
        (base / "tests" / "test_naroth_cli.py").write_text(
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_real_call(self):\n"
            "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n",
            encoding="utf-8",
        )
        with mock.patch.object(
            gap_discovery, "_run_unittest_count", return_value=(None, "no subprocess"),
        ):
            still_open, detail = gap["probe"](base)
        self.assertTrue(still_open, detail)
        self.assertIn("call-count check did not confirm", detail)
        closed, detail = gap["probe"](base)
        self.assertFalse(closed, detail)

    def test_round90_real_call_in_passing_test_closes_gap(self):
        base = self._r90_write_fixture("r90-real-call", _WORKING_MODULE, _PLACEHOLDER)
        gap = self._r90_gap(base)
        self.assertTrue(gap["probe"](base)[0])
        (base / "tests" / "test_naroth_cli.py").write_text(
            "import unittest\n"
            "from naroth_cli import samplemod\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_real_call(self):\n"
            "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n",
            encoding="utf-8",
        )
        inspect = selfdev._inspect_code(base)
        self.assertNotIn("samplemod.py.add_numbers", inspect["untested"])
        closed, detail = gap["probe"](base)
        self.assertFalse(closed, detail)
        self.assertIn("tests/test_naroth_cli.py:", detail)
        self.assertIn("tests.test_naroth_cli.T.test_real_call", detail)
        self.assertIn("pass", detail)
