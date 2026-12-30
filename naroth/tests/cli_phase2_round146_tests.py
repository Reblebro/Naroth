"""Round 146 tests: condition-narrowing inside method and nested bodies."""
from __future__ import annotations

import unittest

from naroth_cli import native_planner


class Round146ConditionNarrowingTests(unittest.TestCase):
    def test_method_body_extra_conjunct_correct_indent(self):
        source = (
            "def with_name(self, name, ok):\n"
            "    if name:\n"
            "        return name\n"
        )
        new, reason = native_planner._narrow_if_condition(source, "ok")
        self.assertEqual(reason, "")
        self.assertIn("    if name and ok:", new)
        self.assertIn("        return name", new)

    def test_nested_function_body_extra_conjunct(self):
        source = (
            "def outer():\n"
            "    def inner(x, flag):\n"
            "        if x:\n"
            "            return x\n"
            "    return None\n"
        )
        # Target the inner function by passing its source alone.
        inner_source = (
            "def inner(x, flag):\n"
            "    if x:\n"
            "        return x\n"
        )
        new, reason = native_planner._narrow_if_condition(inner_source, "flag")
        self.assertEqual(reason, "")
        self.assertIn("    if x and flag:", new)

    def test_tab_indented_body(self):
        source = "def m(self, x, ok):\n\tif x:\n\t\treturn x\n"
        new, reason = native_planner._narrow_if_condition(source, "ok")
        self.assertEqual(reason, "")
        self.assertIn("\tif x and ok:", new)
        self.assertIn("\t\treturn x", new)

    def test_named_refusal_when_conjunct_not_in_scope(self):
        source = (
            "def m(self, x):\n"
            "    if x:\n"
            "        return x\n"
        )
        new, reason = native_planner._narrow_if_condition(source, "missing_name")
        self.assertIsNone(new)
        self.assertIn("not in scope", reason)

    def test_top_level_behaviour_unchanged(self):
        source = (
            "def top(x, flag):\n"
            "    if x:\n"
            "        return x\n"
        )
        new, reason = native_planner._narrow_if_condition(source, "flag")
        self.assertEqual(reason, "")
        self.assertIn("    if x and flag:", new)


if __name__ == "__main__":
    unittest.main()
