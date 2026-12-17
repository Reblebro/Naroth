import json
import os
import tempfile
import unittest
from pathlib import Path
import exercise_demo33


class ExerciseDemo33Tests(unittest.TestCase):
    def test_main_writes_eight_real_exercise_reports(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                exercise_demo33.main()
                rows = json.loads(Path('self-development-v33.json').read_text())
            finally:
                os.chdir(old)
        self.assertEqual(len(rows), 8)
        self.assertEqual(len({r['task'] for r in rows}), 8)
        self.assertTrue(all(r['report']['status'] == 'domain_matched' for r in rows))


if __name__ == '__main__':
    unittest.main()
