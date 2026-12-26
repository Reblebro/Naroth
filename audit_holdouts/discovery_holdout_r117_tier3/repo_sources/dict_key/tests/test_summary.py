import unittest

from inventory.summary import has_stock, stock_total


class SummaryTests(unittest.TestCase):
    def test_total_with_store(self):
        self.assertEqual(stock_total({"warehouse": 4, "store": 6}), 10)

    def test_warehouse_only(self):
        self.assertEqual(stock_total({"warehouse": 5}), 5)

    def test_empty(self):
        self.assertEqual(stock_total({}), 0)

    def test_has_stock_warehouse(self):
        self.assertTrue(has_stock({"warehouse": 1}))


if __name__ == "__main__":
    unittest.main()
