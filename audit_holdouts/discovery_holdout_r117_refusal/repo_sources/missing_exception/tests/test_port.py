import unittest

from config.port import parse_port


class PortTests(unittest.TestCase):
    def test_blank_port_rejected(self):
        with self.assertRaises(ValueError):
            parse_port("   ")

    def test_blank_port_is_zero(self):
        self.assertEqual(parse_port("   "), 0)

    def test_valid_port(self):
        self.assertEqual(parse_port("8080"), 8080)


if __name__ == "__main__":
    unittest.main()
