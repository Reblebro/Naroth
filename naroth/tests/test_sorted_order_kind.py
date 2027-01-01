"""Kind tests for the sorted-order mutation.

An order fix sorts the sequence a join walks. It may fire only when the
failure shows two strings with the same words in two different orders.
"""

import unittest

from naroth_cli import native_planner


class TestOrderPairFiring(unittest.TestCase):
    def test_fires_on_two_orders_of_the_same_words(self):
        text = "assert 'beta alpha' == 'alpha beta'"
        self.assertTrue(native_planner._order_pair_firing(text))

    def test_fires_with_double_quotes(self):
        text = 'AssertionError: "gamma alpha beta" != "alpha beta gamma"'
        self.assertTrue(native_planner._order_pair_firing(text))

    def test_no_fire_when_the_order_is_the_same(self):
        text = "assert 'alpha beta' == 'alpha beta'"
        self.assertFalse(native_planner._order_pair_firing(text))

    def test_no_fire_when_the_words_differ(self):
        text = "assert 'beta alpha' == 'alpha gamma'"
        self.assertFalse(native_planner._order_pair_firing(text))

    def test_no_fire_for_one_word_strings(self):
        text = "assert 'b' == 'a'"
        self.assertFalse(native_planner._order_pair_firing(text))

    def test_no_fire_for_blank_text(self):
        self.assertFalse(native_planner._order_pair_firing(""))
        self.assertFalse(native_planner._order_pair_firing(None))


if __name__ == "__main__":
    unittest.main()