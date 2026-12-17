import unittest
from pathlib import Path
import torch
import native
import cognition_train97 as c

ROOT = Path(__file__).resolve().parent


class CognitionTrainTests(unittest.TestCase):
    def test_replay_rows_split_and_loss(self):
        train, validation = c.replay_rows(ROOT / 'retrieval-train.jsonl')
        self.assertGreater(len(train), 0)
        self.assertGreater(len(validation), 0)
        for row in train[:5] + validation[:5]:
            self.assertEqual(row[0], native.BOS)
            self.assertEqual(row[-1], native.EOS)
        torch.set_num_threads(1)
        torch.manual_seed(5)
        model = native.Seth(context=32, dim=16, heads=2, layers=1)
        loss = c.replay_loss(model, validation[:16], 32)
        self.assertIsInstance(loss, float)
        self.assertGreater(loss, 0)

    def test_dev_score_counts_domains(self):
        rows = c.items(24, 97054, True)
        torch.manual_seed(5)
        model = native.Seth(context=64, dim=16, heads=2, layers=1)
        result = c.dev_score(model, rows, 64)
        self.assertEqual(result['total'], 24)
        self.assertEqual(len(result['domains']), 6)
        self.assertEqual(sum(result['domains']), result['correct'])
        self.assertTrue(0 <= result['correct'] <= 24)


if __name__ == '__main__':
    unittest.main()
