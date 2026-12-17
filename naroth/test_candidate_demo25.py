import unittest
from pathlib import Path
from unittest.mock import patch
import candidate_demo25 as c


class CandidateDemoTests(unittest.TestCase):
    def test_run_with_previous_memory_module_on_real_pattern_subset(self):
        with patch.object(c, 'PATTERNS', c.PATTERNS[:2]):
            r = c.run(str(Path(c.__file__).with_name('lesson_memory.py')))
        self.assertEqual(r['summary']['tasks'], 2)
        self.assertEqual(r['summary']['solved'], 2)
        self.assertEqual(r['summary']['final_checks'], 304)
        self.assertTrue(r['summary']['integrity'])
        self.assertEqual(r['summary']['old_fit_calls'], 0)
        self.assertEqual(r['summary']['new_fit_calls'], 0)
        self.assertEqual(len(r['rows']), 2)
        for row in r['rows']:
            self.assertTrue(row['solved'])
            self.assertGreaterEqual(row['old_median_seconds'], 0)
            self.assertGreaterEqual(row['new_median_seconds'], 0)


if __name__ == '__main__':
    unittest.main()
