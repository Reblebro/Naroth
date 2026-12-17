import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import curriculum

ROOT = Path(__file__).resolve().parent


class CurriculumTests(unittest.TestCase):
    def test_build_writes_disjoint_corpus_in_temp_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            shutil.copyfile(ROOT / 'legacy.jsonl', temp / 'legacy.jsonl')
            with patch.object(curriculum, 'ROOT', temp), redirect_stdout(io.StringIO()):
                curriculum.build()
            train = [json.loads(x) for x in (temp / 'corpus.jsonl').read_text().splitlines()]
            validation = [json.loads(x) for x in (temp / 'validation.jsonl').read_text().splitlines()]
            self.assertGreater(len(train), 0)
            self.assertGreater(len(validation), 0)
            self.assertFalse({x['text'].strip() for x in train} & {x['text'].strip() for x in validation})
            self.assertTrue(all('text' in x for x in train + validation))


if __name__ == '__main__':
    unittest.main()
