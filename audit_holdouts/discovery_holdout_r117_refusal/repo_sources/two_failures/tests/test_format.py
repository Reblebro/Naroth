import unittest

from textfmt.format import compact, initials


class FormatTests(unittest.TestCase):
    def test_compact_removes_spaces(self):
        self.assertEqual(compact("a b c"), "abc")

    def test_initials_uppercase(self):
        self.assertEqual(initials("Ada Lovelace"), "AL")

    def test_compact_plain(self):
        self.assertEqual(compact("abc"), "abc")


if __name__ == "__main__":
    unittest.main()
