import unittest

from shop.pricing import line_total


def check(actual, expected):
    if actual != expected:
        raise AssertionError(f"expected {expected!r}, got {actual!r}")


class PricingTests(unittest.TestCase):
    def test_line_total_for_pair(self):
        check(line_total(3, 4), 12)

    def test_line_total_for_two_twos(self):
        check(line_total(2, 2), 4)
