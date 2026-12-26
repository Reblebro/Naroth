import unittest
from moddiff.moddiff import moddiff

class TestModdiff(unittest.TestCase):
    def test_moddiff(self):
        self.assertEqual(moddiff(10, 3), 1)


if __name__ == "__main__":
    unittest.main()
