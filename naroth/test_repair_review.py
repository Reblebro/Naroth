import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import repair_review


class RepairReviewMainTests(unittest.TestCase):
    def test_main_reviews_local_files_on_finite_domain(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            baseline = temp / 'base.py'
            baseline.write_text('def add(x,y):\n    return x-y\n')
            candidate = temp / 'cand.py'
            candidate.write_text('def add(x,y):\n    return x+y\n')
            reference = temp / 'ref.py'
            reference.write_text('def add(x,y):\n    return x+y\n')
            domain = temp / 'domain.json'
            domain.write_text(json.dumps({'function': 'add', 'axes': [[-2, 0, 2], [-1, 1]]}))
            stdout = io.StringIO()
            argv = ['repair_review.py', 'repair-review', str(baseline), str(candidate),
                    str(reference), str(domain)]
            with patch.object(sys, 'argv', argv), redirect_stdout(stdout):
                repair_review.main()
            result = json.loads(stdout.getvalue())
            self.assertEqual(result['status'], 'domain_matched')
            self.assertEqual(result['counts']['total'], 6)
            self.assertEqual(result['counts']['candidate_pass'], 6)
            self.assertEqual(result['counts']['regressions'], 0)
            self.assertGreater(result['counts']['improvements'], 0)


if __name__ == '__main__':
    unittest.main()
