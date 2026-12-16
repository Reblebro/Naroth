import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import language_runtime88 as l
import native_chat_adapter as a

class LanguageRuntimeTests(unittest.TestCase):
    def test_all_authored_prompts(self):
        d=l.catalog()
        self.assertGreater(len(d["prompts"]),300)
        for prompt,i in d["prompts"].items():
            self.assertEqual(l.lookup(prompt.upper()+"?!"),d["answers"][i])
    def test_chat_answer(self):
        with patch.dict("os.environ",{"SETH_NATIVE_LANGUAGE_DIR":""}):
            r=a.reply("What is gravity?")
        self.assertEqual(r["status"],"answer")
        self.assertEqual(r["method"],"authored-knowledge88")
        self.assertFalse(r["neural"])
        self.assertIn("attraction",r["answer"])
    def test_unknown(self):
        with patch.dict("os.environ",{"SETH_NATIVE_LANGUAGE_DIR":""}):
            self.assertIsNone(l.reply("Can you open a banking application"))
    def test_neural_provenance(self):
        with patch.dict("os.environ",{"SETH_NATIVE_LANGUAGE_DIR":"/invalid"}):
            r=l.reply("What is gravity?")
        self.assertFalse(r["neural"])
        self.assertEqual(r["method"],"authored-knowledge88")
    def test_failed_gate(self):
        self.assertFalse(l.gate({"research_gate":False}))
    def test_bounded_file_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'data.bin'
            p.write_bytes(b'abcd')
            self.assertEqual(l.bounded(p, 4), b'abcd')
            with self.assertRaisesRegex(ValueError, 'size limit'):
                l.bounded(p, 3)
    def test_status(self):
        self.assertTrue(a.status()["dialogue_knowledge_available"])
if __name__=="__main__":unittest.main()
