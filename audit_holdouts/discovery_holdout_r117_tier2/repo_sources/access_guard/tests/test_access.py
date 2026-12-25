import unittest

from shipping.access import ROLES, access_level, is_known_role


class AccessTests(unittest.TestCase):
    def test_access_level_valid(self):
        self.assertEqual(access_level("staff", 2), 4)

    def test_known_role(self):
        self.assertTrue(is_known_role("admin"))

    def test_unknown_role(self):
        self.assertFalse(is_known_role("root"))

    def test_role_table_size(self):
        self.assertEqual(len(ROLES), 3)


if __name__ == "__main__":
    unittest.main()
