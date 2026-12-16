import unittest
import lesson_demo24 as demo


class LessonDemo24Tests(unittest.TestCase):
    def test_run_reuses_saved_lesson_memory(self):
        result = demo.run()
        summary = result['summary']
        self.assertEqual(summary['tasks'], len(demo.PATTERNS))
        self.assertEqual(len(result['rows']), len(demo.PATTERNS))
        self.assertEqual(summary['solved'], sum(row['successful'] for row in result['rows']))
        self.assertEqual(summary['unsolved'], summary['tasks'] - summary['solved'])
        self.assertEqual(summary['automatic_memory_hits'],
                         sum(row['memory_hit'] for row in result['rows'] if row['successful']))
        self.assertTrue(summary['integrity'])
        self.assertGreater(summary['knowledge_records'], 0)


if __name__ == '__main__':
    unittest.main()
