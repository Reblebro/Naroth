import unittest
from dialogue82 import splits,normalized,metrics,calibrate,UNKNOWN
class DialogueTests(unittest.TestCase):
    def test_disjoint(self):
        splits4=splits()
        self.assertEqual(len(splits4),4)
        self.assertTrue(all(splits4))
        for i,a in enumerate(splits4):
            for b in splits4[:i]:
                self.assertFalse({normalized(p) for p,_ in a}&{normalized(p) for p,_ in b})
    def test_calibration_abstains(self):
        rows=[{"expected":0,"predicted":0,"confidence":.9,"margin":.8},
              {"expected":UNKNOWN,"predicted":1,"confidence":.6,"margin":.3}]
        t,m=calibrate(rows);r=metrics(rows,t,m)
        self.assertEqual(r["correct_answers"],1)
        self.assertEqual(r["wrong_answers"],0)
        self.assertEqual(r["unknown_rejected"],1)
if __name__=="__main__":unittest.main()
