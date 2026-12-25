import unittest

from labels.codes import format_code
from tests.helpers import check


class LabelTests(unittest.TestCase):
    def test_zero_padded_code(self):
        number = 7
        expected = "007"
        check(format_code(number), expected)

    def test_three_digit_code(self):
        number = 123
        expected = "123"
        check(format_code(number), expected)

    def test_three_digit_hundreds_code(self):
        number = 500
        expected = "500"
        check(format_code(number), expected)


if __name__ == "__main__":
    unittest.main()
