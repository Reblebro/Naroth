import unittest
from text.norm import slug

class TestNorm(unittest.TestCase):
    def test_slug(self):
        self.assertEqual(slug("  Hello World  "), "hello_world")

if __name__ == "__main__":
    unittest.main()
