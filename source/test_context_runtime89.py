import unittest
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
    def test_context_adapter_preserves_provenance(self):
        with patch.object(runtime,"reply",return_value={"status":"ok","answer":"3.","verified":True,"neural":True}):
            r=adapter.reply("User: Remember amber = 3.\nSeth: Noted.\nUser: What is amber?\nSeth:")
        self.assertEqual(r["answer"],"3.")
        self.assertTrue(r["verified"])
if __name__=="__main__":unittest.main()
