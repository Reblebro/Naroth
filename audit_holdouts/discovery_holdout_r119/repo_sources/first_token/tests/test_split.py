import unittest
from tokens.split import first_token

class TestSplit(unittest.TestCase):
    def test_first_token(self):
        self.assertEqual(first_token("a\tb"), "a")


if __name__ == "__main__":
    unittest.main()
