import unittest

from access.levels import can_enter


class LevelTests(unittest.TestCase):
    def test_adult_at_boundary_can_enter(self):
        self.assertTrue(can_enter(18))

    def test_underage_cannot_enter(self):
        self.assertFalse(can_enter(17))

    def test_older_adult_can_enter(self):
        self.assertTrue(can_enter(25))
