import unittest
from pathlib import Path
from unittest.mock import patch
import retrieval_benchmark
import retrieval_curriculum

ROOT = Path(__file__).resolve().parent


class RetrievalBenchmarkTests(unittest.TestCase):
    def test_run_scores_real_model_on_small_real_case(self):
        real = list(retrieval_curriculum.build(48, 62397, 'check_'))[:1]
        ref, header, last = real[0]['text'].splitlines()
        with patch.object(retrieval_benchmark, 'build', return_value=real):
            result = retrieval_benchmark.run([ROOT / 'seed/best.pt'])
        self.assertEqual(len(result), 1)
        row = result[0]
        self.assertEqual(row['model'], str(ROOT / 'seed/best.pt'))
        self.assertEqual(row['step'], 10100)
        self.assertEqual(row['total'], 1)
        self.assertEqual(len(row['cases']), 1)
        case = row['cases'][0]
        self.assertEqual(case['prompt'], header + '\n    return ')
        self.assertEqual(case['expected'], last.removeprefix('    return '))
        self.assertEqual(case['status'], 'experimental_suggestion')
        self.assertTrue(case['grounded_match'])
        self.assertEqual(row['grounded'], sum(c['grounded_match'] for c in row['cases']))
        self.assertEqual(row['plain'], sum(c['plain_match'] for c in row['cases']))
        self.assertEqual(row['references'], sum(c['status'] == 'experimental_suggestion' for c in row['cases']))


if __name__ == '__main__':
    unittest.main()
