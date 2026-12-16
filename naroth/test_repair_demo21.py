import unittest
import repair_demo21 as demo


class RepairDemoTests(unittest.TestCase):
    def test_cases_are_generated_with_disjoint_fit_and_validation(self):
        rows = list(demo.cases())
        self.assertEqual(len(rows), 24)
        self.assertEqual(len(demo.FAMILIES), 24)
        for body, prompt, fit, held in rows:
            self.assertTrue(body.startswith('def calc_'))
            self.assertTrue(prompt.endswith('return '))
            self.assertEqual(fit['function'], held['function'])
            self.assertGreaterEqual(len(fit['cases']), 24)
            self.assertGreaterEqual(len(held['cases']), 64)
            fit_args = {tuple(c['args']) for c in fit['cases']}
            held_args = {tuple(c['args']) for c in held['cases']}
            self.assertFalse(fit_args & held_args)

    def test_run_repairs_local_cases_without_file_changes(self):
        report = demo.run()
        self.assertEqual(report['summary']['tasks'], 24)
        self.assertEqual(len(report['rows']), 24)
        self.assertEqual(report['summary']['validated_proposals'],
                         sum(r['status'] == 'validated_proposal' for r in report['rows']))
        self.assertEqual(report['summary']['candidate_validation_pass'],
                         sum(r['candidate_pass'] for r in report['rows']))
        self.assertEqual(report['summary']['validation_cases'],
                         sum(r['validation_total'] for r in report['rows']))
        self.assertIn('Targeted synthetic arithmetic bugs', report['scope'])


if __name__ == '__main__':
    unittest.main()
