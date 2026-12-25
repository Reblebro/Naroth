import unittest

from billing.split import split_bill, tip_cents


class SplitTests(unittest.TestCase):
    def test_split_bill(self):
        self.assertEqual(split_bill(1000, 3), 333)

    def test_split_bill_no_people(self):
        self.assertEqual(split_bill(1000, 0), 0)

    def test_tip_cents(self):
        self.assertEqual(tip_cents(2000), 200)


if __name__ == "__main__":
    unittest.main()
