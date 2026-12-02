"""Independent envelope and multi-file plan tests, not natural repair evidence."""
import tempfile,unittest
from pathlib import Path
from continuance_judge109 import Refused,sha
from perpetuity import verify as v
import continuance_replay110 as r
import singularity_judge111 as j
import test_continuance109_judge as fixtures

class ReusableJudge(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.IdentityTests("test_valid_two_file")
        self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.freeze,self.patch=self.f.candidate()
        ops=[]
        for path in ("a.py","b.py"):
            o=dict(path=path,source_sha256=sha(b"value = 1\n"),start=8,end=9,preimage="1",replacement="2",kind="comparison",line=1)
            ops.append(dict(o,id=r.canon_digest(o)))
        selected=dict(scope=["a.py","b.py"],changes={p:"value = 2\n" for p in ("a.py","b.py")},
                      preimages=self.freeze["scope"],postimages={p:sha(b"value = 2\n") for p in ("a.py","b.py")},
                      operations=ops,production_authorized=False)
        self.plan=dict(format=j.PLAN_FORMAT,source=self.freeze["parent"],tree=self.freeze["parent_tree"],
                       phase="awaiting_review",production_authorized=False,
                       events=dict(reproduced={},planned={},proposed={"operations":ops},tested={"selected":selected},awaiting_review={}))
    def verify(self,scope=None):
        raw=v.canon(self.plan);f=dict(self.freeze,plan_sha256=sha(raw))
        return j.validate_plan(self.f.repo,f,raw,{"a.py","b.py"} if scope is None else scope)
    def test_exact_two_file(self):
        _,s=self.verify()
        self.assertEqual(s["scope"],["a.py","b.py"])
    def test_partial_operation(self):
        self.plan["events"]["tested"]["selected"]["operations"].pop()
        with self.assertRaises(Refused):self.verify()
    def test_unapproved_scope(self):
        with self.assertRaises(Refused):self.verify({"a.py"})
    def test_forged_postimage(self):
        self.plan["events"]["tested"]["selected"]["changes"]["a.py"]="value = 9\n"
        with self.assertRaises(Refused):self.verify()
    def test_tampered_operation_digest(self):
        self.plan["events"]["tested"]["selected"]["operations"][0]["id"]="0"*64
        with self.assertRaises(Refused):self.verify()
    def test_span_stale_even_with_recomputed_identity(self):
        o=self.plan["events"]["tested"]["selected"]["operations"][0]
        o["preimage"]="9";o["id"]=r.canon_digest({k:z for k,z in o.items() if k!="id"})
        with self.assertRaises(Refused):self.verify()
    def test_exact_envelope_and_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            for n in j.MEMBERS:(p/n).write_bytes(n.encode())
            e=dict(format=j.FORMAT,family="lexical-b",files={n:sha(n.encode()) for n in j.MEMBERS},fixture_only=True,production_authorized=False)
            raw=v.canon(e);self.assertEqual(set(j.packet(p,raw,sha(raw))),j.MEMBERS)
            with self.assertRaises(Refused):j.packet(p,raw,"0"*64)
            (p/"plan.json").write_text("altered")
            with self.assertRaises(Refused):j.packet(p,raw,sha(raw))
    def test_envelope_extra_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            for n in j.MEMBERS:(p/n).write_bytes(n.encode())
            e=dict(format=j.FORMAT,family="lexical-b",files={n:sha(n.encode()) for n in j.MEMBERS},fixture_only=True,production_authorized=False)
            raw=v.canon(e);(p/"private.pem").write_text("not permitted")
            with self.assertRaises(Refused):j.packet(p,raw,sha(raw))
    def test_activated_parent_binding(self):
        m=dict(sequence=402,commit=self.freeze["parent"],files={"continuance_worker108.py":{"sha256":"1"*64}})
        raw=v.canon(m);slot=v.slotname(m,raw);p=dict(task="next",slot=slot,manifest_sha256=sha(raw),worker_sha256="1"*64,prior_tasks=["earlier"],pid=123)
        f=dict(self.freeze,plan_sha256="2"*64)
        a=dict(format="naroth-synchrony-activation-v1",fixture_only=True,production_authorized=False,owner_activated=False,
               retained_state=True,candidate=f["parent"],next_plan_sha256=f["plan_sha256"],next_task="next",
               first=dict(task="earlier"),activated=dict(phase="healthy",active=slot,health_verified=True,process=dict(ready=True,model_sha256=r.MODEL,slot=slot)),
               next=dict(phase="candidate_ready",source=f["parent"],candidate=f["plan_sha256"],task=p["task"],slot=slot,worker_pid=123))
        j.activation_binding(a,p,m,raw,f)
        for change in (dict(next_plan_sha256="3"*64),dict(retained_state=False),dict(candidate="0"*40),dict(owner_activated=True)):
            with self.subTest(change=change),self.assertRaises(Refused):j.activation_binding(dict(a,**change),p,m,raw,f)
if __name__=="__main__":unittest.main()
