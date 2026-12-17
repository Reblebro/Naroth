import json
import os
import random
import tempfile
import unittest
from pathlib import Path
import torch
import native
import native_conversation68 as conv


class NativeConversation68Tests(unittest.TestCase):
    def test_code_rows_reads_local_corpora_and_builds_variations(self):
        text = 'def demo(x):\n    return x+1\n'
        line = json.dumps({'text': text}) + '\n'
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            (temp / 'corpus.jsonl').write_text(line)
            (temp / 'copy-corpus.jsonl').write_text(line)
            os.chdir(temp)
            try:
                rows = conv.code_rows(128)
            finally:
                os.chdir(old)
        self.assertGreater(len(rows), 0)
        for ids, start in rows:
            self.assertEqual(ids[0], native.BOS)
            self.assertEqual(ids[-1], native.EOS)
            self.assertEqual(start, 0)
            self.assertLessEqual(len(ids) - 1, 128)
        self.assertEqual(native.decode(rows[0][0][1:-1]), text)
        self.assertEqual(native.decode(rows[1][0][1:-1]), text)

    def test_batches_builds_masked_tensors(self):
        torch.set_num_threads(1)
        chat = [([native.BOS] + native.encode('hello') + [native.EOS], 1)]
        code = [([native.BOS] + native.encode('def f(x):\n    return x\n') + [native.EOS], 0)]
        x, y = conv.batches(chat, code, random.Random(3))
        self.assertEqual(tuple(x.shape), tuple(y.shape))
        self.assertEqual(x.shape[0], 16)
        self.assertTrue((y == -100).any())
        self.assertEqual(int(y[0, 0]), -100)
        self.assertTrue((x >= 0).all())
        self.assertTrue(((y == -100) | ((y >= 0) & (y < native.VOCAB))).all())


if __name__ == '__main__':
    unittest.main()
