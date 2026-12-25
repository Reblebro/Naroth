import unittest

from calc.prices import discounted_total


class PriceTests(unittest.TestCase):
    def test_discounted_total_uses_percent(self):
        prices = [10, 20]
        percent = 10
        subtotal = sum(prices)
        expected = subtotal - subtotal * percent // 100
        self.assertEqual(discounted_total(prices, percent), expected)
