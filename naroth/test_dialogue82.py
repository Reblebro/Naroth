import unittest
from dialogue82 import splits,normalized,metrics,calibrate,accepted,UNKNOWN
class DialogueTests(unittest.TestCase):
    def test_disjoint(self):
        splits4=splits()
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
        self.assertTrue(accepted(rows[0],.9,.8))
        self.assertFalse(accepted(rows[0],.9001,.8))
        self.assertFalse(accepted(rows[0],.9,.8001))
    def test_encode_forward_and_predict_with_small_model(self):
        import torch
        from dialogue82 import encode,Dialogue,predict,LENGTH
        encoded=encode('Hello')
        self.assertEqual(len(encoded),LENGTH)
        self.assertEqual(encoded[:5],[ord(c) for c in 'hello'])
        self.assertTrue(all(v==0 for v in encoded[5:]))
        with self.assertRaises(ValueError):encode('café')
        torch.manual_seed(5)
        model=Dialogue()
        logits=model(torch.tensor([encoded]))
        self.assertEqual(tuple(logits.shape),(1,UNKNOWN+1))
        self.assertTrue(torch.isfinite(logits).all())
        rows=predict(model,[('hello',0),('open the browser',UNKNOWN)])
        self.assertEqual(len(rows),2)
        for row in rows:
            self.assertIn('prompt',row);self.assertIn('expected',row);self.assertIn('predicted',row)
            self.assertIsInstance(row['predicted'],int)
            self.assertTrue(0<=row['predicted']<=UNKNOWN)
            self.assertIsInstance(row['confidence'],float)
            self.assertIsInstance(row['margin'],float)
if __name__=="__main__":unittest.main()
