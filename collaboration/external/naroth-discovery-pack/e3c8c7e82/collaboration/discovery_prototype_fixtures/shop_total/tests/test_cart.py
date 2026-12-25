import unittest

from shop.cart import line_total


class CartTests(unittest.TestCase):
    def test_line_total_multiplies_quantity_and_price(self):
        self.assertEqual(line_total(3, 4), 12)

    def test_line_total_for_two_items(self):
        self.assertEqual(line_total(2, 2), 4)

    def test_line_total_for_zero(self):
        self.assertEqual(line_total(0, 0), 0)
