import argparse, json, tempfile, unittest
from pathlib import Path
import torch
import native, develop, waypoints, benchmark
ROOT=Path(__file__).resolve().parent
class Upgrade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):torch.set_num_threads(2)
    def test_tokenizer(self):self.assertEqual(native.decode(native.encode('Seth λ 中文')),'Seth λ 中文')
    def test_expand_preserves_logits(self):
        a,_=native.load(ROOT/'genesis.pt');b,_=develop.expand(ROOT/'genesis.pt',192);a.eval();b.eval();x=torch.tensor([[native.BOS,1,2,3,4,5]])
        with torch.no_grad():torch.testing.assert_close(a(x),b(x))
    def test_causal(self):
        m=native.Seth(context=8,dim=16,heads=2,layers=1).eval()
        with torch.no_grad():torch.testing.assert_close(m(torch.tensor([[1,2,3,4]]))[:,:2],m(torch.tensor([[1,2,8,9]]))[:,:2])
    def test_validation_separate(self):
        for prefix in ['','copy-']:
            tr={json.loads(s)['text'].strip() for s in (ROOT/(prefix+'corpus.jsonl')).read_text().splitlines()};va={json.loads(s)['text'].strip() for s in (ROOT/(prefix+'validation.jsonl')).read_text().splitlines()};self.assertFalse(tr&va)
            for p,e in benchmark.CASES:self.assertNotIn((p+e).strip(),tr)
    def test_checkpoint_resume(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d);a=argparse.Namespace(threads=2,batch=4,corpus=ROOT/'corpus.jsonl',validation=ROOT/'validation.jsonl',output=out,resume=False,genesis=ROOT/'genesis.pt',context=192,lr=.0006,steps=2,every=1,archive_every=1);develop.train(a);m,c=native.load(out/'latest.pt');self.assertEqual(c['step'],1502);a.resume=True;develop.train(a);_,c=native.load(out/'latest.pt');self.assertEqual(c['step'],1504);self.assertTrue((out/'best.pt').exists());self.assertEqual(len(list(out.glob('step-*.pt'))),3)
    def test_index_history(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);root=base/'project';root.mkdir();p=root/'lib.rs';p.write_text('fn renderer() { }');db=base/'index.sqlite';self.assertEqual(waypoints.index(db,root)['changed'],1);self.assertEqual(waypoints.index(db,root)['changed'],0);rid=waypoints.search(db,root,'renderer')[0]['revision'];p.write_text('fn renderer_new() { }');self.assertEqual(waypoints.index(db,root)['changed'],1);self.assertEqual(waypoints.revision(db,rid)['body'],'fn renderer() { }');p.unlink();self.assertEqual(waypoints.index(db,root)['removed'],1);self.assertEqual(waypoints.search(db,root,'renderer'),[])
    def test_index_isolation(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);a=base/'a';b=base/'b';a.mkdir();b.mkdir();(a/'a.py').write_text('renderer = 1');(b/'b.py').write_text('renderer = 2');(a/'.secret.py').write_text('renderer = 3');(a/'link.py').symlink_to(b/'b.py');db=base/'memory.db';waypoints.index(db,a);waypoints.index(db,b);self.assertEqual([x['path'] for x in waypoints.search(db,a,'renderer')],['a.py'])
    def test_manual_notes_compatible(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'notes.db';i=native.remember(p,'build','passed','log');self.assertEqual(i,native.remember(p,'build','passed','log'));self.assertEqual(native.recall(p,'passed')[0][0],i)
    def test_final_checkpoint(self):
        m,c=native.load(ROOT/'seed'/'latest.pt');self.assertEqual(c['step'],10100);self.assertEqual(m.config['context'],192);self.assertEqual(c['objective'],'balanced-v1')
if __name__=='__main__':unittest.main()
