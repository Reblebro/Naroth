"""Test actual persisted neural predictions, not a replacement arithmetic oracle."""
import subprocess,sys,tempfile,unittest
from pathlib import Path
import torch
from neural76 import Brain,table,Compose,evaluate
SCRIPT=Path(__file__).resolve().with_name("neural76.py")
class Specialist(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  torch.set_num_threads(2)
  cls.tmp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.tmp.cleanup)
  out=Path(cls.tmp.name)/"neural76-output"
  subprocess.run([sys.executable,"-B",str(SCRIPT),"--threads","2","--steps","2500","--out",str(out)],cwd=SCRIPT.parent,check=True,capture_output=True,text=True,timeout=120)
  m=Brain();m.load_state_dict(torch.load(out/"digit-brain.pt",weights_only=True));cls.t,cls.correct,cls.total=table(m)
 def test_all_facts(self):
  self.assertEqual(self.correct,self.total);self.assertEqual(self.total,1400)
 def test_new_compositions(self):
  r=evaluate(self.t,seed=7619,n=250)
  self.assertEqual(set(r["scores"]),{"1","3","5","10"})
  for s in r["scores"].values():
   self.assertEqual(s["total"],250);self.assertEqual(s["exact_trace"],s["total"])
  self.assertGreater(r["neural_transitions"],0)
 def test_signed_and_zero(self):
  c=Compose(self.t)
  self.assertEqual(c.execute(-999,[(0,1000),(2,-99),(1,-99),(2,0)]),[1,-99,0,0])
 def test_no_oracle_fallback(self):
  t=dict(self.t);t[(0,1,1,0)]=(0,9)
  self.assertEqual(Compose(t).execute(1,[(0,1)]),[9])
 def test_bounds(self):
  with self.assertRaises(ValueError):Compose(self.t).execute(0,[(2,5)]*33)
if __name__=="__main__":unittest.main()
