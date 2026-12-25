import unittest

from text.slug import slugify


class SlugTests(unittest.TestCase):
    def test_simple_title(self):
        self.assertEqual(slugify("Hello World"), "hello-world")

    def test_extra_spaces(self):
        self.assertEqual(slugify("  Big   Day "), "big-day")

    def test_single_word(self):
        self.assertEqual(slugify("One"), "one")


if __name__ == "__main__":
    unittest.main()
