import io
import unittest
import torch
import approve_language88 as approval
from language87 import Brain, Tokenizer


class ApprovalCheckpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tok = Tokenizer([])
        cls.model = Brain(len(cls.tok.bytes), 96)
        cls.weights = cls.model.state_dict()

    def checkpoint(self, **overrides):
        value = {'merges': [], 'dim': 96, 'weights': self.weights}
        value.update(overrides)
        buf = io.BytesIO()
        torch.save(value, buf)
        return buf.getvalue()

    def test_accepts_valid_checkpoint(self):
        model, tok = approval.validate_checkpoint(self.checkpoint())
        self.assertEqual(len(tok.bytes), len(self.tok.bytes))
        self.assertEqual(model.head.weight.shape, (len(self.tok.bytes), 96))
        self.assertFalse(model.training)

    def test_rejects_invalid_configuration(self):
        with self.assertRaises(ValueError):
            approval.validate_checkpoint(self.checkpoint(merges=[[1, 1]]))
        with self.assertRaises(ValueError):
            approval.validate_checkpoint(self.checkpoint(dim=95))

    def test_rejects_nonfinite_weights(self):
        weights = {k: (torch.full_like(v, float('nan')) if k == 'norm.weight' else v)
                   for k, v in self.weights.items()}
        with self.assertRaisesRegex(ValueError, 'nonfinite'):
            approval.validate_checkpoint(self.checkpoint(weights=weights))


if __name__ == '__main__':
    unittest.main()
