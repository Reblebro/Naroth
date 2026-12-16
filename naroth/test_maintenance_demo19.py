import unittest
import maintenance_demo19 as demo


class MaintenanceDemoTests(unittest.TestCase):
    def test_run_reports_transitive_imports_and_disposable_edits(self):
        result = demo.run()
        self.assertEqual(result['modules'], len(demo.sd.MODULES))
        self.assertEqual(len(result['rows']), result['modules'])
        self.assertEqual(result['test_files'], len(demo.sp.TESTS))
        self.assertEqual(result['direct_module_test_pairs'], sum(r['direct_tests'] for r in result['rows']))
        self.assertEqual(result['transitive_module_test_pairs'], sum(r['transitive_tests'] for r in result['rows']))
        self.assertIn('hardware.py', [r['module'] for r in result['rows']])
        self.assertTrue(result['integrity_ok'])
        self.assertTrue(result['repeat_plan_reused'])


if __name__ == '__main__':
    unittest.main()
