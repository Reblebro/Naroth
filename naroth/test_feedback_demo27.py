import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
import feedback_demo27


class FeedbackDemo27Tests(unittest.TestCase):
    def test_main_writes_review_artifacts_in_temp_cwd(self):
        old = os.getcwd()
        source = Path(feedback_demo27.__file__).resolve().parent / 'hardware.py'
        before = source.read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                stdout = io.StringIO()
                with redirect_stdout(stdout):
                    feedback_demo27.main()
                names = sorted(p.name for p in Path(tmp).iterdir())
                self.assertEqual(names, ['feedback-reply-v27.json', 'feedback-review-v27.json',
                                         'feedback-ticket-v27.json', 'self-development-v27.json'])
                summary = json.loads((Path(tmp) / 'self-development-v27.json').read_text())
                ticket = json.loads((Path(tmp) / 'feedback-ticket-v27.json').read_text())
                reply = json.loads((Path(tmp) / 'feedback-reply-v27.json').read_text())
                review = json.loads((Path(tmp) / 'feedback-review-v27.json').read_text())
            finally:
                os.chdir(old)
        self.assertEqual(before, source.read_bytes())
        self.assertEqual(summary['valid_notes'], 1)
        self.assertEqual(summary['invalid_total'], 14)
        self.assertEqual(summary['invalid_rejected'], 14)
        self.assertEqual(len(summary['cases']), 14)
        self.assertTrue(all(case['rejected'] for case in summary['cases']))
        self.assertTrue(summary['archive_reused'])
        self.assertEqual(summary['revision_links'], 1)
        self.assertEqual(summary['integrity'], 'ok')
        self.assertTrue(summary['source_unchanged'])
        self.assertFalse(summary['claims_verified'])
        self.assertEqual(summary['live_edits'], 0)
        self.assertEqual(ticket['kind'], 'maintenance-review-ticket-v1')
        self.assertEqual(len(ticket['fingerprint']), 64)
        self.assertEqual(reply['kind'], 'maintenance-review-notes-v1')
        self.assertEqual(reply['ticket'], ticket['fingerprint'])
        self.assertEqual(review['kind'], 'maintenance-feedback-review-v1')
        self.assertEqual(review['status'], 'anchors_matched')
        self.assertEqual(review['ticket'], ticket['fingerprint'])
        self.assertEqual(review['notes'][0]['category'], 'question')
        self.assertEqual(len(review['notes']), 1)
        self.assertIn('invalid_rejected', stdout.getvalue())


if __name__ == '__main__':
    unittest.main()
