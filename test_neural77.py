import unittest
import torch
from neural77 import Router,TRAIN,DEV,TEST,normalize,encode,evaluate
class RouterTests(unittest.TestCase):
 def test_disjoint_templates(self):
  sets=[{normalize(p.format(n=123)) for group in split for p in group} for split in (TRAIN,DEV,TEST)]
  for i in range(3):
   for j in range(i):self.assertFalse(sets[i]&sets[j])
 def test_number_normalization(self):
  self.assertEqual(encode(" Add -19 "),encode("add 300"))
 def test_persisted_candidate(self):
  torch.set_num_threads(2)
  m=Router();m.load_state_dict(torch.load("neural77-output/router.pt",weights_only=True))
  self.assertEqual(evaluate(m,TRAIN)["correct"],44)
  result=evaluate(m,TEST)
  self.assertGreaterEqual(result["correct"],12)
  print("Verified raw classifier accuracy:",result["correct"],"/",result["total"])
if __name__=="__main__":unittest.main()
