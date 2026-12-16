import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import native_chat_adapter as adapter
import context_runtime89 as runtime

class ContextRuntimeTests(unittest.TestCase):
    def test_noncontext(self):
        self.assertIsNone(runtime.reply("hello"))
    def test_no_config(self):
        with patch.dict("os.environ",{"SETH_NATIVE_CONTEXT_DIR":""}):
            r=adapter.reply("User: Remember amber = 3.\nSeth: Noted.\nUser: What is amber?\nSeth:")
        self.assertEqual(r["status"],"unavailable")
        self.assertFalse(r["neural"])
    def test_gate_rejects_incomplete(self):
        self.assertFalse(runtime.report_passes({"research_gate":True,"results":{}}))
    def test_load_rejects_missing_configuration(self):
        with patch.dict("os.environ",{"SETH_NATIVE_CONTEXT_DIR":"","SETH_NATIVE_CONTEXT_SHA256":""}):
            with self.assertRaisesRegex(ValueError,"not configured"): runtime.load()
        with patch.dict("os.environ",{"SETH_NATIVE_CONTEXT_DIR":"","SETH_NATIVE_CONTEXT_SHA256":"not-a-digest"}):
            with self.assertRaisesRegex(ValueError,"not configured"): runtime.load()
    def test_load_requires_absolute_directory(self):
        with patch.dict("os.environ",{"SETH_NATIVE_CONTEXT_DIR":"relative/path","SETH_NATIVE_CONTEXT_SHA256":"a"*64}):
            with self.assertRaisesRegex(ValueError,"absolute context directory required"): runtime.load()
    def test_load_checks_files_and_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp); digest=hashlib.sha256(b"pointer-bytes").hexdigest()
            env={"SETH_NATIVE_CONTEXT_DIR":str(folder),"SETH_NATIVE_CONTEXT_SHA256":digest}
            with patch.dict("os.environ",env):
                with self.assertRaises(FileNotFoundError): runtime.load()
                (folder/"report.json").write_text(json.dumps({"research_gate":False,"results":{},"pointer_sha256":digest}))
                (folder/"pointer.pt").write_bytes(b"pointer-bytes")
                with self.assertRaisesRegex(ValueError,"approval mismatch"): runtime.load()
    def test_context_adapter_preserves_provenance(self):
        with patch.object(runtime,"reply",return_value={"status":"ok","answer":"3.","verified":True,"neural":True}):
            r=adapter.reply("User: Remember amber = 3.\nSeth: Noted.\nUser: What is amber?\nSeth:")
        self.assertEqual(r["answer"],"3.")
        self.assertTrue(r["verified"])
if __name__=="__main__":unittest.main()
