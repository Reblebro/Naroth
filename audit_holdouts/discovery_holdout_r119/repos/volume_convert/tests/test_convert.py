import unittest
from volume.convert import liters_to_ml

class TestConvert(unittest.TestCase):
    def test_liters_to_ml(self):
        self.assertEqual(liters_to_ml(2), 2000)


if __name__ == "__main__":
    unittest.main()
