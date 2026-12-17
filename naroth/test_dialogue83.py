import unittest
from dialogue83 import augmented,Evidence,decision,calibrate,summarize,UNKNOWN
class Agreement(unittest.TestCase):
    def test_split(self):
        t,d,o,h,f=augmented()
        self.assertEqual(len(f),28)
        self.assertGreater(len(t),400)
    def test_lexical_disagreement(self):
        e=Evidence([("hello seth",0),("open an application",UNKNOWN)])
        self.assertEqual(e.compare("open application")[0],UNKNOWN)
        r={"predicted":0,"confidence":.99,"margin":.98,"lexical":UNKNOWN,"similarity":.9,"lexical_margin":.8}
        self.assertFalse(decision(r,(.4,.1,.12,0)))
    def test_gate_counts_abstention(self):
        rows=[{"predicted":0,"expected":0,"confidence":.9,"margin":.8,"lexical":0,"similarity":.8,"lexical_margin":.4},
              {"predicted":1,"expected":UNKNOWN,"confidence":.99,"margin":.98,"lexical":UNKNOWN,"similarity":.8,"lexical_margin":.4}]
        r=summarize(rows,calibrate(rows))
        self.assertEqual(r["wrong_answers"],0);self.assertEqual(r["unknown_rejected"],1);self.assertEqual(r["correct_answers"],1)
    def test_decorate_adds_lexical_evidence(self):
        from dialogue83 import decorate
        train,dev,old,historical,fresh=augmented()
        evidence=Evidence(train)
        rows=[{'prompt':'hello seth','predicted':0,'confidence':.9,'margin':.8,'expected':0}]
        result=decorate(rows,evidence)
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]['prompt'],'hello seth')
        self.assertIn(result[0]['lexical'],range(UNKNOWN+1))
        self.assertIsInstance(result[0]['similarity'],float)
        self.assertIsInstance(result[0]['lexical_margin'],float)
        self.assertGreaterEqual(result[0]['similarity'],0)
if __name__=="__main__":unittest.main()
