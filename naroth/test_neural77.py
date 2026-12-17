import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
import torch
import neural77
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
 def test_train_writes_real_router(self):
  torch.set_num_threads(1)
  with tempfile.TemporaryDirectory() as tmp:
   out=Path(tmp)/"run"
   with contextlib.redirect_stdout(io.StringIO()):
    report=neural77.train(50,out)
   self.assertEqual(report["steps"],50)
   self.assertEqual(report["train"]["correct"],44)
   self.assertEqual(report["dev"]["correct"],10)
   self.assertGreaterEqual(report["test"]["correct"],12)
   saved=torch.load(out/"router.pt",weights_only=True)
   model=Router();model.load_state_dict(saved)
   self.assertEqual(evaluate(model,DEV)["correct"],10)
   self.assertEqual(json.loads((out/"report.json").read_text())["parameters"],report["parameters"])
if __name__=="__main__":unittest.main()
