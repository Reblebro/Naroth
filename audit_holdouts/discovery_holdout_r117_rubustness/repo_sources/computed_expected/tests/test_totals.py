import unittest

from billing.totals import total_with_tax


class TotalsTests(unittest.TestCase):
    def test_total_with_ten_percent_tax(self):
        prices = [120, 180, 300]
        rate = 10
        expected = sum(prices) * (100 + rate) // 100
        self.assertEqual(total_with_tax(prices, rate), expected)

    def test_total_without_tax(self):
        prices = [100, 50]
        rate = 0
        expected = sum(prices) * (100 + rate) // 100
        self.assertEqual(total_with_tax(prices, rate), expected)

    def test_total_with_twenty_percent_tax(self):
        prices = [25, 75]
        rate = 20
        expected = sum(prices) * (100 + rate) // 100
        self.assertEqual(total_with_tax(prices, rate), expected)


if __name__ == "__main__":
    unittest.main()
