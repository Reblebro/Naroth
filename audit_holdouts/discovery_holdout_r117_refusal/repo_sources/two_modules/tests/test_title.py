import unittest

from text.title import clean_title


class TitleTests(unittest.TestCase):
    def test_clean_title(self):
        self.assertEqual(clean_title("  Hello  "), "hello")

    def test_short_title_code(self):
        self.assertEqual(clean_title("X").upper(), "X")


if __name__ == "__main__":
    unittest.main()
