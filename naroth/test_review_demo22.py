import unittest
import review_demo22


class ReviewDemo22Tests(unittest.TestCase):
    def test_run_reports_domain_review_and_biased_examples(self):
        result = review_demo22.run()
        summary = result['summary']
        self.assertEqual(summary['tasks'], 24)
        self.assertEqual(len(result['rows']), 24)
        self.assertEqual(summary['domain_matched'],
                         sum(r['review']['status'] == 'domain_matched' for r in result['rows']))
        self.assertEqual(summary['domain_pass'],
                         sum(r['review']['counts']['candidate_pass'] for r in result['rows']))
        self.assertEqual(summary['domain_regressions'],
                         sum(r['review']['counts']['regressions'] for r in result['rows']))
        self.assertEqual(summary['biased_tasks'], len(result['biased_examples']))
        self.assertEqual(summary['old_detected'],
                         sum(x['old_status'] != 'validated_proposal' for x in result['biased_examples']))
        self.assertEqual(summary['new_detected'],
                         sum(x['review']['status'] == 'domain_mismatch' for x in result['biased_examples']))
        self.assertGreater(summary['finite_domain_cases'], summary['old_heldout_cases'])


if __name__ == '__main__':
    unittest.main()
