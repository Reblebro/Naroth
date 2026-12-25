import unittest

from textops.core import word_count
from textops.legacy import word_count as legacy_word_count


class WordingTests(unittest.TestCase):
    def test_whitespace_word_count(self):
        self.assertEqual(word_count("one\ttwo\nthree"), 3)

    def test_single_space_word_count(self):
        self.assertEqual(word_count("alpha beta"), 2)

    def test_legacy_matches_spaces(self):
        self.assertEqual(legacy_word_count("one two three"), 3)


if __name__ == "__main__":
    unittest.main()
