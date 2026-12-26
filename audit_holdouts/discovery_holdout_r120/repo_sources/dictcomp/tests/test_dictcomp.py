import unittest
from maps.invert import invert

class TestInvert(unittest.TestCase):
    def test_invert(self):
        self.assertEqual(invert({"a": 1, "b": 2}), {1: "a", 2: "b"})

if __name__ == "__main__":
    unittest.main()
