import ast, tempfile, unittest, json
from pathlib import Path
from unittest.mock import Mock
import torch,native,adaptive,intelligence,topics,benchmark
ROOT=Path(__file__).parent
class Intelligence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):torch.set_num_threads(2)
    def test_curriculum_separation(self):
        a=set(intelligence.examples(10000,91827,'learn_'));b=set(intelligence.examples(128,91828,'valid_'));c=set(intelligence.examples(128,91829,'audit_'))
        self.assertFalse(a&b or a&c or b&c)
        for p,e in c:ast.parse(e,mode='eval');self.assertLess(len(p.encode())+len(e.encode())+2,192)
    def test_mask(self):
        p,e=intelligence.examples(1,4,'test_')[0];x,y=intelligence.encode([(p,e)])[0];self.assertEqual(len(x),len(y));self.assertEqual(y[:len(p.encode())],[-100]*len(p.encode()));self.assertEqual(native.decode(y[len(p.encode()):]),e+'\n')
    def test_routing(self):
        for p,e in intelligence.groups(True)['composition']:self.assertEqual(adaptive.route(p),'composition')
        for group in ('plain','reference','reference_fresh'):
            for p,e in intelligence.groups(True)[group]:self.assertEqual(adaptive.route(p),'general')
    def test_invalid_routing(self):
        for p in ('', 'def a(x): return x*x\ndef b(x):\n    return ','def a(x=2): return x*x\ndef a(x):\n    return ', 'def a(x): return x*x\ndef a(x,y):\n    return ','x'*1000):self.assertEqual(adaptive.route(p),'general')
    def test_selected_model_lazy_load(self):
        agent=adaptive.Adaptive(ROOT/'seed/best.pt',ROOT/'seed/composition-best.pt');p,e=intelligence.examples(1,3,'audit_')[0];r=agent.complete(p);self.assertEqual(set(agent.models),{'composition'});self.assertEqual(r['route'],'composition');self.assertFalse(r['verified']);self.assertEqual(r['step'],11450)
        r=agent.complete('def add(x, y):\n    return ');self.assertEqual(r['route'],'general');self.assertEqual(r['step'],10100)
    def test_loaded_model_provenance(self):
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'best.pt';path.write_bytes((ROOT/'seed/best.pt').read_bytes());expected=hashlib.sha256(path.read_bytes()).hexdigest()
            a=adaptive.Adaptive(path,ROOT/'seed/composition-best.pt');r=a.complete('def add(x, y):\n    return ');self.assertEqual(r['model_sha256'],expected)
            path.write_bytes(b'changed');r=a.complete('def add(x, y):\n    return ');self.assertEqual(r['model_sha256'],expected)
    def test_context_limit(self):
        a=adaptive.Adaptive(ROOT/'seed/best.pt',ROOT/'seed/composition-best.pt');self.assertEqual(a.complete('x'*180)['status'],'context_limit')
        with self.assertRaises(ValueError):a.complete('x',81)
    def test_specialist_checkpoint(self):
        m,c=native.load(ROOT/'seed/composition-best.pt');self.assertEqual(c['objective'],'composition-v1');self.assertEqual(c['corpus_sha256'],intelligence.digest());self.assertEqual(c['lineage']['step'],10100);self.assertEqual(sum(p.numel() for p in m.parameters()),266400);self.assertEqual(c['step'],11450)
        _,latest=native.load(ROOT/'seed/composition-latest.pt');self.assertEqual(latest['step'],11600)
    def test_topic_provenance(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'src';root.mkdir();(root/'ref.py').write_text('def f(a,b,c): return (a+b)*c\n');db=Path(d)/'memory.sqlite';topics.create(db,'Math');topics.register(db,'Math',root);topics.refresh(db,'Math');agent=Mock();agent.complete.return_value={'route':'composition','verified':False,'completion':'(x+y)*z'};r=adaptive.complete_topic(agent,db,'Math','def f(x, y, z):\n    return ');self.assertEqual(r['route'],'composition');self.assertGreater(r['evidence']['revision'],0);self.assertIn('ref.py',r['evidence']['path']);self.assertIn('def f(a, b, c)',agent.complete.call_args.args[0]);r=adaptive.complete_topic(agent,db,'Math','def absent(x):\n    return ');self.assertEqual(r['status'],'no_reference')
    def test_resume_guard(self):
        import argparse
        with tempfile.TemporaryDirectory() as d:
            out=Path(d);(out/'latest.pt').write_bytes((ROOT/'seed/composition-latest.pt').read_bytes());a=argparse.Namespace(output=out,model=ROOT/'seed/best.pt',resume=True,threads=2,batch=4,lr=.0004,steps=1,every=1)
            with self.assertRaises(ValueError):intelligence.train(a)
    def test_evaluate_model_scores_small_real_group(self):
        torch.set_num_threads(1);torch.manual_seed(14)
        model=native.Seth(context=256,dim=16,heads=2,layers=1);model.eval()
        item=benchmark.CASES[0]
        result=intelligence.evaluate_model(model,{'tiny':[item]})
        self.assertEqual(result['tiny']['total'],1)
        self.assertEqual(len(result['tiny']['cases']),1)
        row=result['tiny']['cases'][0]
        self.assertEqual(row['prompt'],item[0])
        self.assertEqual(row['expected'],item[1])
        self.assertIsInstance(row['actual'],str)
        self.assertIn(row['match'],(False,True,0,1))
        self.assertEqual(result['tiny']['correct'],int(row['match']))
        self.assertEqual(result['tiny']['correct'],sum(int(x['match']) for x in result['tiny']['cases']))
if __name__=='__main__':unittest.main()
