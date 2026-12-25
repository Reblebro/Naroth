import unittest

from pricing.discounts import discount_price


class DiscountTests(unittest.TestCase):
    def test_high_price_discount(self):
        self.assertEqual(discount_price(250, 20), 200)

    def test_small_price_discount(self):
        self.assertEqual(discount_price(80, 10), 72)

    def test_full_discount(self):
        self.assertEqual(discount_price(100, 100), 0)


if __name__ == "__main__":
    unittest.main()
