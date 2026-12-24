import copy
import unittest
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
        minimum={"old":8,"history":8,"fresh":8,"blind":20}
        results={k:{"correct_answers":v,"wrong_answers":0,"unknown_rejected":1,"unknown":1} for k,v in minimum.items()}
        valid={"research_gate":True,"results":results,"conditional":{"preferred":24}}
        self.assertTrue(l.gate(valid))
        for key,value in (("wrong_answers",1),("correct_answers",7)):
            broken=copy.deepcopy(valid); broken["results"]["old"][key]=value
            self.assertFalse(l.gate(broken))
        broken=copy.deepcopy(valid); broken["results"]["old"]["unknown_rejected"]=0
        self.assertFalse(l.gate(broken))
        broken=copy.deepcopy(valid); broken["conditional"]["preferred"]=23
        self.assertFalse(l.gate(broken))
        broken=copy.deepcopy(valid); broken["research_gate"]=False
        self.assertFalse(l.gate(broken))
    def test_status(self):
        self.assertTrue(a.status()["dialogue_knowledge_available"])
if __name__=="__main__":unittest.main()
