import unittest

from shop.items import second_item


class ItemTests(unittest.TestCase):
    def test_a_second_item_from_two_values(self):
        self.assertEqual(second_item([10, 20]), 20)

    def test_b_second_item_from_three_values(self):
        self.assertEqual(second_item([10, 20, 30]), 20)
