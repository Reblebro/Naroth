import unittest

from sales.prices import discounted_prices


class PriceTests(unittest.TestCase):
    def test_discounted_prices_sum_to_expected_total(self):
        self.assertEqual(sum(discounted_prices([15, 25])), 20)

    def test_discounted_prices_for_two_items(self):
        self.assertEqual(sum(discounted_prices([10, 20])), 20)
