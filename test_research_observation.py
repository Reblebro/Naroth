import hashlib,json,unittest,tempfile
from pathlib import Path
import research_observation as r
def fixture():
    e=dict(benchmark="naroth-praxis-reserve-v4",scope="synthetic",candidate_sha256="a"*64,parent_sha256="b"*64,selected="copy",preferred="parent",installed=False,production_authorized=False,before={"correct":60,"total":240},after={"correct":62,"total":240},free_before={"correct":0,"total":48},free_after={"correct":3,"total":48})
    raw=json.dumps(e).encode()
    s=dict(format="naroth-research-observation-v2",run="123",phase="review_only",active=False,backend="native-neural",checkpoint_sha256="a"*64,parent_sha256="b"*64,preferred="parent",selected="copy",benchmark=e["benchmark"],scope="synthetic",before=60,after=62,total=240,free_before=0,free_after=3,free_total=48,evaluation_sha256=r.sha(raw),waypoint_checkpoint=1,observed_at=100,production_activated=False)
    return s,raw
class ObservationTests(unittest.TestCase):
    def test_readonly_and_freshness(self):
        s,e=fixture();raw=json.dumps(s).encode();a=r.check(raw,e,101)
        self.assertTrue(a["recent_observation"]);self.assertFalse(a["live_inference"]);self.assertFalse(a["production_activated"])
        self.assertFalse(r.check(raw,e,5000)["recent_observation"])
    def test_historical_v1_selection_field(self):
        s,e=fixture();v=json.loads(e);v["benchmark"]="naroth-multiplicity-reserve-v3";v["selection"]="compose";v.pop("selected")
        raw=json.dumps(v).encode()
        s["format"]="naroth-research-observation-v1";s["benchmark"]=v["benchmark"];s["winner"]="compose";s["candidate_sha256"]=s.pop("checkpoint_sha256");s.pop("selected");s.pop("scope");s.pop("backend");s.pop("free_total");s["evaluation_sha256"]=r.sha(raw)
        self.assertEqual(r.check(json.dumps(s).encode(),raw,101)["selected"],"compose")
    def test_logos_v3(self):
        scores={k:dict(choice=60,total=240,free=i,free_total=48) for i,k in enumerate(("v98","praxis","logos"))}
        fields=dict(candidate_sha256="a"*64,parent_sha256="b"*64,preferred_sha256="c"*64,selected="binding",benchmark="naroth-logos-reserve-v5",scope="synthetic")
        e=dict(format="logos-final-v1",**fields,preferred="v98",installed=False,production_authorized=False,scores={k:dict(choice=dict(correct=v["choice"],total=240),free=dict(correct=v["free"],total=48)) for k,v in scores.items()})
        raw=json.dumps(e).encode()
        s=dict(format="naroth-research-observation-v3",**fields,run="123",phase="review_only",active=False,backend="native-neural",scores=scores,evaluation_sha256=r.sha(raw),observed_at=100,waypoint_checkpoint=1,production_activated=False)
        a=r.check(json.dumps(s).encode(),raw,101)
        self.assertEqual(a["scores"]["logos"]["free"],2);self.assertFalse(a["live_inference"])
        self.assertFalse(r.check(json.dumps(s).encode(),raw,5000)["recent_observation"])
        s["scores"]["logos"]["free"]=3
        with self.assertRaises(ValueError):r.check(json.dumps(s).encode(),raw,101)
    def test_invalid(self):
        for k,v in (("active",True),("before",True),("after",63),("scope","other"),("observed_at",1000),("extra","untrusted"),("candidate_sha256","wrong"),("production_activated",True)):
            s,e=fixture();s[k]=v
            with self.subTest(k=k),self.assertRaises(ValueError):r.check(json.dumps(s).encode(),e,101)
    def test_tampered_receipt(self):
        s,e=fixture()
        with self.assertRaises(ValueError):r.check(json.dumps(s).encode(),e+b" ",101)
    def test_duplicate_fields(self):
        with self.assertRaises(ValueError):r.parse(b'{"a":1,"a":2}')
    def test_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"data").write_bytes(b"x");(p/"link").symlink_to(p/"data")
            with self.assertRaises(OSError):r.read(p/"link",10)
if __name__=="__main__":unittest.main()
