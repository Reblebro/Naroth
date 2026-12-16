import io, json, sys, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import torch, native, fast_decode, hardware, runtime_profile
ROOT=Path(__file__).parent
class RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(2);cls.model,_=native.load(ROOT/'seed'/'best.pt');cls.model.eval()
    def test_cpu_quota(self):
        self.assertEqual(hardware.limit_cpu(8,'250000 100000'),3)
        self.assertEqual(hardware.limit_cpu(2,'max 100000'),2)
        self.assertEqual(hardware.limit_cpu(4,'oops'),4)
        self.assertEqual(hardware.limit_cpu(4,'5000 100000'),1)
    def test_inventory(self):
        r=hardware.inventory();self.assertGreaterEqual(r['cpu_budget'],1);self.assertLessEqual(r['cpu_budget'],r['affinity_cpus']);self.assertGreaterEqual(r['disk_free_bytes'],0)
    def test_candidates(self):
        self.assertEqual(hardware.candidates({'cpu_budget':1}),[1]);self.assertEqual(hardware.candidates({'cpu_budget':100}),[1,2,4,6,8])
    def test_fingerprint_stable_across_dynamic_resources(self):
        r=hardware.inventory();s=hardware.signature(r);r['ram_available_bytes']=1;r['disk_free_bytes']=1;self.assertEqual(s,hardware.signature(r));r['affinity_cpus']+=1;self.assertNotEqual(s,hardware.signature(r))
    def test_incremental_logits(self):
        m=self.model;d=fast_decode.Decoder(m);ids=[native.BOS]+native.encode('def add(x, y):')
        with torch.inference_mode():
            torch.testing.assert_close(d.logits(ids),m(torch.tensor([ids]))[0,-1],atol=2e-5,rtol=2e-5)
            for a in native.encode('\n    return x+y'):
                ids.append(a);torch.testing.assert_close(d.logits([a]),m(torch.tensor([ids]))[0,-1],atol=2e-5,rtol=2e-5)
    def test_rollover(self):
        # Short context guarantees repeated rollover even if EOS appears early.
        torch.manual_seed(5);m=native.Seth(context=8,dim=16,heads=2,layers=1).eval();d=fast_decode.Decoder(m)
        ids=[native.BOS,1,2,3,4,5,6,7];d.logits(ids);d.reset();ids=ids[1:]+[8]
        with torch.inference_mode():torch.testing.assert_close(d.logits(ids),m(torch.tensor([ids]))[0,-1],atol=2e-5,rtol=2e-5)
        self.assertEqual(fast_decode.generate(m,'longer than context',20),m.generate_baseline('longer than context',20))
    def test_real_greedy_agreement(self):
        for p,n in runtime_profile.PROMPTS:self.assertEqual(fast_decode.generate(self.model,p,n),self.model.generate_baseline(p,n))
    def test_profiles(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'profile.json';m=ROOT/'seed'/'best.pt';r=hardware.inventory();fp=runtime_profile.fingerprint(m,r)
            self.assertEqual(runtime_profile.selection(m,r,p)['backend'],'baseline')
            profile={'fingerprint':fp,'selected':{'threads':1,'backend':'cached','matches_reference':True}};runtime_profile.save_profile(p,profile)
            self.assertEqual(runtime_profile.selection(m,r,p)['backend'],'cached')
            changed=dict(r,affinity_cpus=r['affinity_cpus']+1);self.assertEqual(runtime_profile.selection(m,changed,p)['backend'],'baseline')
            profile['selected']['threads']=500;runtime_profile.save_profile(p,profile);self.assertEqual(runtime_profile.selection(m,r,p)['backend'],'baseline')
            p.write_text('bad json');self.assertEqual(runtime_profile.selection(m,r,p)['backend'],'baseline')
    def test_tune_persists_and_selects(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'profile.json';m=ROOT/'seed'/'best.pt'
            r=runtime_profile.tune(m,p,repeats=1);self.assertTrue(r['selected']['matches_reference']);self.assertEqual(json.loads(p.read_text()),r)
            model,_=runtime_profile.load_for_inference(m,p);self.assertEqual(model.decode_backend,r['selected']['backend']);self.assertEqual(model.generate('def add(x, y):\n    return ',48),model.generate_baseline('def add(x, y):\n    return ',48))
    def test_model_change_invalidates(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'profile';m=Path(d)/'model';m.write_bytes(b'a');r=hardware.inventory();runtime_profile.save_profile(p,{'fingerprint':runtime_profile.fingerprint(m,r),'selected':{'threads':1,'backend':'cached','matches_reference':True}});m.write_bytes(b'b');self.assertEqual(runtime_profile.selection(m,r,p)['backend'],'baseline')
    def test_malformed_profile_missing_keys_falls_back(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'profile.json';m=ROOT/'seed'/'best.pt';r=hardware.inventory()
            p.write_text(json.dumps({'fingerprint':runtime_profile.fingerprint(m,r)}))
            self.assertEqual(runtime_profile.selection(m,r,p)['backend'],'baseline')
    def test_waypoint_record_is_shared_and_idempotent(self):
        import topics
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'db.sqlite';r={'selected':{'backend':'cached','threads':2},'sample':'measured'}
            a=runtime_profile.record_profile(db,'Seth Runtime',r);b=runtime_profile.record_profile(db,'Seth Runtime',r)
            self.assertEqual(a,b);topics.create(db,'Optimization');topics.link_note(db,'Optimization',a['knowledge'])
            self.assertEqual(topics.show(db,'Optimization')['knowledge'][0]['id'],a['knowledge'])
            self.assertEqual(topics.show(db,'Seth Runtime')['knowledge'][0]['id'],a['knowledge'])
    def test_main_runtime_show_reports_profile_and_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            profile=Path(d)/'profile.json';profile.write_text(json.dumps({'selected':{'backend':'cached','threads':2}}))
            out=io.StringIO()
            with patch.object(runtime_profile,'PROFILE',profile),patch.object(sys,'argv',['runtime_profile.py','runtime-show']),redirect_stdout(out):
                runtime_profile.main()
            self.assertEqual(json.loads(out.getvalue()),{'selected':{'backend':'cached','threads':2}})
            out=io.StringIO()
            with patch.object(runtime_profile,'PROFILE',Path(d)/'missing.json'),patch.object(sys,'argv',['runtime_profile.py','runtime-show']),redirect_stdout(out):
                runtime_profile.main()
            self.assertEqual(json.loads(out.getvalue())['status'],'not tuned')
