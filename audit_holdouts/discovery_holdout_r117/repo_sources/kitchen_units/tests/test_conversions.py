import unittest

from kitchen.conversions import cups_to_milliliters, grams_to_ounces, tablespoons_to_teaspoons


class ConversionTests(unittest.TestCase):
    def test_cups_to_milliliters(self):
        self.assertAlmostEqual(cups_to_milliliters(2), 473.176, places=3)

    def test_grams_to_ounces(self):
        self.assertAlmostEqual(grams_to_ounces(28.3495), 1.0, places=4)

    def test_tablespoons_to_teaspoons(self):
        self.assertEqual(tablespoons_to_teaspoons(4), 12)


if __name__ == "__main__":
    unittest.main()
