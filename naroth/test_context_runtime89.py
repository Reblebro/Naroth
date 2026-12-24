import copy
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
        results={name:{"total":128,"correct":128,"wrong":0,"abstained":0} for name in ("normal","transfer","long","branch")}
        old_context={name:{kind:{"total":n,"correct":n,"wrong":0,"abstained":0} for kind in ("recall","distractor","update","combine")} for name,n in (("v80_test",48),("v80_transfer",24))}
        valid={"research_gate":True,"results":results,"old_context":old_context,"stress":{"correct":256,"total":256}}
        self.assertTrue(runtime.report_passes(valid))
        for section,key,value in ((("results","normal"),"wrong",1),(("old_context","v80_test","recall"),"correct",47),(("stress",),"total",255)):
            broken=copy.deepcopy(valid); target=broken
            for part in section: target=target[part]
            target[key]=value
            self.assertFalse(runtime.report_passes(broken))
        broken=copy.deepcopy(valid); broken["research_gate"]=False
        self.assertFalse(runtime.report_passes(broken))
    def test_context_adapter_preserves_provenance(self):
        message="User: Remember amber = 3.\nSeth: Noted.\nUser: What is amber?\nSeth:"
        with patch.object(runtime,"reply",return_value={"status":"ok","answer":"3.","verified":True,"neural":True,"method":"native-context89"}) as reply:
            r=adapter.reply(message)
        reply.assert_called_once_with(message)
        self.assertEqual(r["status"],"ok")
        self.assertEqual(r["answer"],"3.")
        self.assertTrue(r["verified"])
        self.assertTrue(r["neural"])
        self.assertEqual(r["method"],"native-context89")
        self.assertEqual(r["model"],adapter.MODEL)
if __name__=="__main__":unittest.main()
