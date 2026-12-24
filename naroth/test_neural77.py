import subprocess,sys,tempfile,unittest
from pathlib import Path
import torch
from neural77 import Router,TRAIN,DEV,TEST,normalize,encode,evaluate
SCRIPT=Path(__file__).resolve().with_name("neural77.py")
class RouterTests(unittest.TestCase):
 def test_disjoint_templates(self):
  sets=[{normalize(p.format(n=123)) for group in split for p in group} for split in (TRAIN,DEV,TEST)]
  for i in range(3):
   for j in range(i):self.assertFalse(sets[i]&sets[j])
 def test_number_normalization(self):
  self.assertEqual(encode(" Add -19 "),encode("add 300"))
 def test_persisted_candidate(self):
  torch.set_num_threads(2)
  with tempfile.TemporaryDirectory() as tmp:
   out=Path(tmp)/"neural77-output"
   subprocess.run([sys.executable,"-B",str(SCRIPT),"--steps","1000","--out",str(out)],cwd=SCRIPT.parent,check=True,capture_output=True,text=True,timeout=120)
   m=Router();m.load_state_dict(torch.load(out/"router.pt",weights_only=True))
   train=evaluate(m,TRAIN)
   self.assertEqual((train["correct"],train["total"]),(44,44))
   result=evaluate(m,TEST)
   self.assertEqual((result["correct"],result["total"]),(14,15))
   self.assertEqual(len(result["examples"]),15)
   print("Verified raw classifier accuracy:",result["correct"],"/",result["total"])
if __name__=="__main__":unittest.main()
