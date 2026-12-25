import unittest

from pricing.discount import sale_price


class DiscountTests(unittest.TestCase):
    def test_default_discount_is_ten_percent(self):
        self.assertEqual(sale_price(100), 90)

    def test_explicit_twenty_percent(self):
        self.assertEqual(sale_price(100, 20), 80)

    def test_explicit_ten_percent(self):
        self.assertEqual(sale_price(200, 10), 180)
