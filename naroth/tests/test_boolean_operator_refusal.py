import unittest

from naroth.naroth_cli import native_planner as np


class TestBooleanOperatorNotRefused(unittest.TestCase):
    def test_and_to_or_not_weak_patch(self):
        # An and->or flip must not be refused by the weak-patch gate.
        self.assertIsNone(np._weak_patch_reason("def f(x, y):\n    return x and y\n",
                                                 "def f(x, y):\n    return x or y\n"))

    def test_or_to_and_not_weak_patch(self):
        self.assertIsNone(np._weak_patch_reason("def f(x, y):\n    return x or y\n",
                                                 "def f(x, y):\n    return x and y\n"))

    def test_dropped_condition_still_refused(self):
        # Dropping a clause is still a weak patch.
        self.assertIsNotNone(np._weak_patch_reason("def f(x, y):\n    return x and y\n",
                                                   "def f(x, y):\n    return x\n"))
