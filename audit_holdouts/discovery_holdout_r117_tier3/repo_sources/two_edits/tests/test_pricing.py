import unittest

from pricing.discount import discounted_total, label
from pricing.parse import parse_price


class PricingTests(unittest.TestCase):
    def test_discounted_total(self):
        self.assertEqual(discounted_total("$50", 20), 4000)

    def test_zero_price(self):
        self.assertEqual(parse_price("$0"), 0)

    def test_zero_discounted(self):
        self.assertEqual(discounted_total("$0", 50), 0)

    def test_label(self):
        self.assertEqual(label("$5"), "price $5")


if __name__ == "__main__":
    unittest.main()
