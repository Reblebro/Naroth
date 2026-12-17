import importlib.util
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KEYWORDS = {'if','in','as','is','or','and','for','not','def','try','with','else','class','from','pass','yield','global','return','lambda','raise','while','break','import','continue','del','except','finally','assert','nonlocal','async','await','match','case','type','sum','len','max','min','list','dict','bool','abs','sorted','range'}


class IdentifierTests(unittest.TestCase):
    def test_name_avoids_keywords_and_writes_only_temp_copy(self):
        repo_outputs = [ROOT / 'copy-corpus.jsonl', ROOT / 'copy-validation.jsonl']
        before = {p: (p.read_bytes() if p.exists() else None) for p in repo_outputs}
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            shutil.copyfile(ROOT / 'identifiers.py', temp / 'identifiers.py')
            shutil.copyfile(ROOT / 'corpus.jsonl', temp / 'corpus.jsonl')
            spec = importlib.util.spec_from_file_location('identifiers_tmp', temp / 'identifiers.py')
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            corpus = temp / 'copy-corpus.jsonl'
            validation = temp / 'copy-validation.jsonl'
            self.assertTrue(corpus.is_file())
            self.assertTrue(validation.is_file())
            self.assertGreater(corpus.stat().st_size, 500000)
            self.assertGreater(len(validation.read_text().splitlines()), 0)
            first = json.loads(corpus.read_text().splitlines()[0])
            self.assertIn('text', first)
            names = [module.name() for _ in range(100)]
            self.assertGreater(len(set(names)), 50)
            for value in names:
                self.assertRegex(value, r'^[a-z]{2,8}$')
                self.assertNotIn(value, module.blocked)
                self.assertNotIn(value, KEYWORDS)
        after = {p: (p.read_bytes() if p.exists() else None) for p in repo_outputs}
        self.assertEqual(before, after)

    def test_name_generates_valid_identifiers_directly(self):
        import identifiers
        names = [identifiers.name() for _ in range(50)]
        self.assertGreater(len(set(names)), 25)
        for value in names:
            self.assertRegex(value, r'^[a-z]{2,8}$')
            self.assertNotIn(value, identifiers.blocked)
            self.assertNotIn(value, KEYWORDS)


if __name__ == '__main__':
    unittest.main()
