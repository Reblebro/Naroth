import unittest

from textkit.words import first_word, word_count


class WordTests(unittest.TestCase):
    def test_word_count(self):
        self.assertEqual(word_count("one two three"), 3)

    def test_first_word(self):
        self.assertEqual(first_word("hello world"), "hello")

    def test_first_word_empty(self):
        self.assertEqual(first_word(""), "")


if __name__ == "__main__":
    unittest.main()
