import sys,tempfile,unittest,time,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/"perpetuity"))
import continuance as c,continuance_approval as a,verify as v,build
class Tests(unittest.TestCase):
    def config(self):
        return dict(format=c.SCHEMA,enabled=True,interval_seconds=60,session_seconds=120,daily_seconds=600,max_sessions=4,image="sha256:"+"a"*64,min_free_bytes=134217728,max_load_per_cpu=1.,allow_battery=False,authority="review-only")
    def test_policy_default_and_invalid(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"development.json";self.assertIsNone(c.policy(p));v.record(p,self.config());self.assertEqual(c.policy(p),self.config())
            for change in ({"authority":"production"},{"session_seconds":3600},{"enabled":1},{"max_sessions":100},{"image":"latest"},{"daily_seconds":90}):
                v.record(p,self.config()|change)
                with self.assertRaises(ValueError):c.policy(p)
            v.record(p,self.config());p.chmod(0o644)
            with self.assertRaises(ValueError):c.policy(p)
    def test_approval_binding(self):
        now=int(time.time());raw,data=build.build({"runtime.py":b"pass\n","engine.py":b"pass\n"},402,"b"*40,"c"*40,now)
        r=dict(format="continuance-approval-review-v1",decision="pending_owner_review",production_authorized=False,parent="a"*40,commit="b"*40,tree="c"*40,manifest_sha256=v.sha(raw),bundle_sha256=v.sha(data),sequence=402)
        target="d"*64;dec=a.request(r,"isolated-test",target,now+60,now)
        def check(dec=dec,r=r,raw=raw,data=data,parent="a"*40,channel="isolated-test",target=target,revoked=(),when=now):
            return a.check(dec,r,raw,data,parent,channel,target,revoked,when)
        self.assertTrue(check()["fixture_only"])
        for args in ({"parent":"e"*40},{"channel":"production"},{"target":"f"*64},{"revoked":[v.sha(v.canon(dec))]},{"when":now+61},{"raw":raw+b" "},{"data":data+b"x"},{"dec":dec|{"sequence":403}},{"r":r|{"commit":"f"*40}}):
            with self.assertRaises(ValueError):check(**args)
if __name__=="__main__":unittest.main()
