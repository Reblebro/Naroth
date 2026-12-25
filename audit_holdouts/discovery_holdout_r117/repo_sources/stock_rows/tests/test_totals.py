import unittest

from stock.totals import low_stock, total_units


class TotalsTests(unittest.TestCase):
    def test_total_units(self):
        rows = [{"units": "4"}, {"units": "6"}]
        self.assertEqual(total_units(rows), 10)

    def test_total_units_empty(self):
        self.assertEqual(total_units([]), 0)

    def test_low_stock(self):
        rows = [
            {"name": "bolts", "units": "4"},
            {"name": "nuts", "units": "12"},
        ]
        self.assertEqual(low_stock(rows, 5), ["bolts"])


if __name__ == "__main__":
    unittest.main()
