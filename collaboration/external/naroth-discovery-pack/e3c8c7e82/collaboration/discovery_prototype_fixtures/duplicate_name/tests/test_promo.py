import unittest

from pricing.promo import total_price


class PromoTests(unittest.TestCase):
    def test_promo_total_for_pairs(self):
        self.assertEqual(total_price(3, 4), 12)

    def test_promo_total_for_two_twos(self):
        self.assertEqual(total_price(2, 2), 4)

    def test_promo_total_for_zero(self):
        self.assertEqual(total_price(0, 0), 0)
