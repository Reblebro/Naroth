import unittest

from billing.fees import base_fee, minimum_fee, opening_fee


class FeeTests(unittest.TestCase):
    def test_base_fee_uses_first_entry(self):
        self.assertEqual(base_fee([10]), 10)

    def test_minimum_fee_uses_first_entry(self):
        self.assertEqual(minimum_fee([20]), 20)

    def test_opening_fee_uses_first_entry(self):
        self.assertEqual(opening_fee([30]), 30)
