import unittest

from pricing.discount import discount


class DiscountTests(unittest.TestCase):
    def test_discount_computed(self):
        price = 80
        percent = 15
        expected = price * (100 - percent) // 100 + 1
        self.assertEqual(discount(price, percent), expected)

    def test_documented_example(self):
        self.assertEqual(discount(80, 15), 68)


if __name__ == "__main__":
    unittest.main()
