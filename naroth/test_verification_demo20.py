import unittest
import verification_demo20 as demo


class VerificationDemoTests(unittest.TestCase):
    def test_run_prioritizes_cases_on_archived_sources(self):
        result = demo.run()
        self.assertEqual(result['modules'], len(demo.sd.MODULES))
        self.assertEqual(result['symbols_with_matches'], len(result['rows']))
        self.assertEqual(result['file_review_case_opportunities'],
                         sum(r['file_review_cases'] for r in result['rows'] if r['reduction'] is not None))
        self.assertEqual(result['prioritized_case_opportunities'],
                         sum(r['prioritized_cases'] for r in result['rows'] if r['reduction'] is not None))
        self.assertGreater(result['total_unique_top_level_symbols'], 0)
        self.assertGreaterEqual(result['median_report_ms'], 0)
        self.assertIsInstance(result['hardware_example'], dict)
        self.assertGreater(result['hardware_example']['file_review_cases'], 0)
        self.assertTrue(result['integrity_ok'])


if __name__ == '__main__':
    unittest.main()
