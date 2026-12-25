import unittest

from confcheck.validator import config_exit_code


class ValidatorTests(unittest.TestCase):
    def test_valid_config_exits_zero(self):
        self.assertEqual(config_exit_code({"name": "shop", "port": 8080}), 0)

    def test_missing_name_exits_one(self):
        self.assertEqual(config_exit_code({"port": 8080}), 1)

    def test_missing_port_exits_one(self):
        self.assertEqual(config_exit_code({"name": "shop"}), 1)

    def test_non_mapping_exits_two(self):
        self.assertEqual(config_exit_code(None), 2)


if __name__ == "__main__":
    unittest.main()
