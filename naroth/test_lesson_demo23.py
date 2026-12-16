import unittest
import lesson_demo23 as demo


class LessonDemo23Tests(unittest.TestCase):
    def test_run_scores_old_and_new_teaching_against_final_domain(self):
        result = demo.run()
        summary = result['summary']
        self.assertEqual(summary['tasks'], len(demo.PATTERNS))
        self.assertEqual(len(result['rows']), len(demo.PATTERNS))
        self.assertEqual(summary['old_solved'],
                         sum(row['old_review']['status'] == 'domain_matched' for row in result['rows']))
        self.assertEqual(summary['new_solved'],
                         sum(bool(row['new_report']['final_review'] and
                                  row['new_report']['final_review']['status'] == 'domain_matched')
                             for row in result['rows']))
        self.assertEqual(summary['total'], sum(row['old_review']['counts']['total'] for row in result['rows']))
        self.assertGreaterEqual(summary['old_pass'], 0)
        self.assertGreaterEqual(summary['new_pass'], 0)


if __name__ == '__main__':
    unittest.main()
