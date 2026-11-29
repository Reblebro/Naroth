import argparse, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import torch, native
import overnight74 as t

class Overnight(unittest.TestCase):
    def test_disjoint_and_generated(self):
        dev=t.evaluation_set(7402,48);test=t.evaluation_set(7403,96,[p for p,_ in dev])
        self.assertEqual(len({p for p,_ in dev+test}),144)
        import random
        blocked={p for p,_ in dev+test}
        for r,start in t.reasoning_batch(random.Random(3),100,128,blocked):
            self.assertNotIn(native.decode(r[1:start+1]),blocked)
    def test_gate(self):
        base={"code":7,"syntax":8,"chat":2,"smoke":2,"reasoning":0}
        self.assertTrue(t.eligible(dict(base,reasoning=3),base))
        self.assertFalse(t.eligible(dict(base,reasoning=3,code=6),base))
    def test_resume(self):
        torch.set_num_threads(1)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);base=p/"seed.pt"
            m=native.Seth(context=128,dim=16,heads=2,layers=1)
            native.save({"config":m.config,"model":m.state_dict(),"step":0,"validation_loss":None},base)
            replay=[t.row("def f(x):"," return x",256)]
            def run(state,steps):
                args=argparse.Namespace(base=base,state=p/state,threads=1,batch=4,hours=1,steps=steps,
                    checkpoint_every=1,evaluate_every=100,max_temp=85)
                with patch.object(t,"chat_rows",return_value=replay),patch.object(t,"code_rows",return_value=replay),patch.object(t,"evaluate",return_value={"reasoning":0,"code":0,"syntax":0,"chat":0,"smoke":0}),patch.object(t,"temperatures",return_value=[]):
                    return t.run(args)
            self.assertEqual(run("split",2),2)
            self.assertEqual(run("split",2),4)
            self.assertEqual(run("full",4),4)
            a,_=native.load(p/"split/latest.pt");b,_=native.load(p/"full/latest.pt")
            for k,v in a.state_dict().items():self.assertTrue(torch.equal(v,b.state_dict()[k]),k)
            self.assertFalse((p/"split/best.pt").exists())
    def test_temperature(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"hwmon0";p.mkdir();(p/"name").write_text("coretemp");(p/"temp1_input").write_text("81500")
            self.assertEqual(t.temperatures(Path(d)),[81.5])
if __name__=="__main__":unittest.main()
