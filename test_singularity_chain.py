"""Two-transition authority mechanics only. Synthetic signed observations."""
import os
import sys
import tempfile
import subprocess
import time
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent/"perpetuity"))
import build
from perpetuity import verify as v, convergence_approval as a, synchrony_review as review
from perpetuity import singularity_chain as chain


class ChainTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.now=int(time.time());self.model="a"*64
        self.keys={name:self.key(name) for name in ("release","decision","judge","observer","other")}
        self.dep=v.canon({"fixture":"dependency"});self.migration=v.canon({"fixture":"preserve"})
        self.parent,self.pb=self.package(401,"1","2",1)
        self.initial_sig=self.sign(self.parent,"release")
        self.a=self.evidence(self.parent,402,"3","4",2,"b","c")
        self.b=self.evidence(self.a["manifest"],403,"5","6",3,"d","e")
        self.controller=chain.FixtureChain(private_key=self.root/"release",release_public_key=self.keys["release"],
            decision_public_key=self.keys["decision"],observer_public_key=self.keys["observer"],instance="f"*64,
            parent_manifest=self.parent,parent_signature=self.initial_sig,parent_bundle=self.pb,
            dependencies=self.dep,migration=self.migration,model_sha256=self.model,first_pins=self.pins(self.a))
    def key(self,n):
        p=self.root/n
        subprocess.run(["/usr/bin/openssl","genpkey","-algorithm","ED25519","-out",str(p)],check=True)
        p.chmod(0o600)
        return subprocess.check_output(["/usr/bin/openssl","pkey","-in",str(p),"-pubout"])
    def sign(self,raw,n):
        p=self.root/"msg";p.write_bytes(raw)
        return subprocess.check_output(["/usr/bin/openssl","pkeyutl","-sign","-rawin","-inkey",str(self.root/n),"-in",str(p)])
    def package(self,seq,commit,tree,x):
        return build.build({"runtime.py":b"pass\n","engine.py":f"VALUE={x}\n".encode()},seq,commit*40,tree*40,self.now)
    def evidence(self,parent,seq,commit,tree,x,task,patch):
        pm=v.parse(parent);raw,bundle=self.package(seq,commit,tree,x)
        plan=v.canon(dict(format="continuance-plan-v1",source=pm["commit"],tree=pm["tree"],
            manifest_sha256=v.sha(parent),slot=v.slotname(pm,parent),production_authorized=False,
            phase="awaiting_review",task=task*64))
        q=dict(format=review.VERDICT_FORMAT,parent=pm["commit"],parent_tree=pm["tree"],candidate=commit*40,
            candidate_tree=tree*40,patch_sha256=patch*64,plan_sha256=v.sha(plan),scope=["engine.py"],
            structural_verified=True,semantic_verified=True,production_authorized=False,
            manifest_sha256=v.sha(raw),bundle_sha256=v.sha(bundle),model_sha256=self.model,
            dependencies_sha256=v.sha(self.dep),migration_sha256=v.sha(self.migration),sequence=seq,
            baseline={"passed":1,"total":2},candidate_result={"passed":2,"total":2},
            regressions={"passed":193,"total":193},crash_frames={"passed":13,"total":13},
            negative_controls={"passed":1,"total":1},limits=["synthetic observations only"])
        vr=v.canon(q)
        return dict(manifest=raw,bundle=bundle,plan=plan,verdict=vr,verdict_signature=self.sign(vr,"judge"),
                    judge_public_key=self.keys["judge"])
    def pins(self,e):
        return dict(manifest_sha256=v.sha(e["manifest"]),verdict_sha256=v.sha(e["verdict"]),
                    judge_sha256=v.sha(e["judge_public_key"]),plan_sha256=v.sha(e["plan"]),
                    patch_sha256=v.parse(e["verdict"])["patch_sha256"])
    def approve(self,e):
        record=self.controller.review_candidate(**e);now=int(time.time())
        decision=v.canon(a.decision(record,"approved",now,now+120))
        return self.controller.sign_next(**e,decision=decision,decision_signature=self.sign(decision,"decision"))
    def observation(self,prev,e,challenge,next_e=None,**change):
        m=v.parse(e["manifest"])
        o=dict(format=chain.OBS_FORMAT,target=self.controller.target,challenge=challenge,sequence=m["sequence"],
            commit=m["commit"],tree=m["tree"],manifest_sha256=v.sha(e["manifest"]),previous_manifest_sha256=v.sha(prev),
            model_sha256=self.model,ready=True,state_preserved=True,
            next_plan_sha256=v.sha(next_e["plan"]) if next_e else None,
            next_task=v.parse(next_e["plan"])["task"] if next_e else None,
            checked=int(time.time()),fixture_only=True,production_authorized=False)
        return v.canon(o|change)
    def test_same_key_two_transitions_and_stage(self):
        pub=self.root/"release.pub";pub.write_bytes(self.keys["release"])
        store=self.root/"store";(store/"slots").mkdir(parents=True)
        old=v.stage(store,self.parent,self.initial_sig,self.pb,pub);v.set_pointer(store,"current",old.name)
        sig,r,nonce=self.approve(self.a);slot=v.stage(store,self.a["manifest"],sig,self.a["bundle"],pub)
        v.set_pointer(store,"previous",old.name);v.set_pointer(store,"current",slot.name)
        o=self.observation(self.parent,self.a,nonce,self.b)
        self.controller.accept_activation(o,self.sign(o,"observer"))
        self.controller.pin_successor(self.pins(self.b))
        sig2,r2,nonce2=self.approve(self.b);slot2=v.stage(store,self.b["manifest"],sig2,self.b["bundle"],pub)
        v.set_pointer(store,"previous",slot.name);v.set_pointer(store,"current",slot2.name)
        o2=self.observation(self.a["manifest"],self.b,nonce2)
        final=self.controller.accept_activation(o2,self.sign(o2,"observer"))
        self.assertTrue(final["complete"]);self.assertTrue(final["authority_closed"])
        self.assertEqual([x["sequence"] for x in final["transitions"]],[402,403])
        self.assertEqual(r["release_key_sha256"],r2["release_key_sha256"])
        self.assertEqual(v.installed(store,slot2.name,pub)[1]["sequence"],403)
        with self.assertRaises(ValueError):self.controller.pin_successor(self.pins(self.b))
    def test_no_successor_before_witness(self):
        with self.assertRaises(ValueError):self.controller.pin_successor(self.pins(self.b))
        _,_,nonce=self.approve(self.a)
        with self.assertRaises(ValueError):self.controller.review_candidate(**self.b)
        with self.assertRaises(ValueError):self.controller.pin_successor(self.pins(self.b))
        o=self.observation(self.parent,self.a,nonce,self.b)
        with self.assertRaises(ValueError):self.controller.accept_activation(o,self.sign(o,"other"))
    def test_bad_activation_never_advances(self):
        _,_,nonce=self.approve(self.a)
        for change in ({"challenge":"0"*64},{"ready":False},{"state_preserved":False},
                       {"previous_manifest_sha256":"0"*64},{"model_sha256":"0"*64},
                       {"next_task":"b"*64},{"checked":self.now-100},
                       {"production_authorized":True},{"sequence":403}):
            with self.subTest(change=change):
                o=self.observation(self.parent,self.a,nonce,self.b,**change)
                with self.assertRaises(ValueError):self.controller.accept_activation(o,self.sign(o,"observer"))
        self.assertEqual(self.controller.receipt()["transitions"],[])
    def test_exact_observed_successor_and_replay(self):
        _,_,nonce=self.approve(self.a);o=self.observation(self.parent,self.a,nonce,self.b)
        self.controller.accept_activation(o,self.sign(o,"observer"))
        with self.assertRaises(ValueError):self.controller.accept_activation(o,self.sign(o,"observer"))
        with self.assertRaises(ValueError):self.controller.pin_successor(self.pins(self.b)|{"plan_sha256":"0"*64})
        with self.assertRaises(ValueError):self.controller.pin_successor(self.pins(self.b)|{"patch_sha256":"c"*64})
        self.controller.pin_successor(self.pins(self.b))
        with self.assertRaises(ValueError):self.controller.review_candidate(**(self.b|{"plan":self.a["plan"]}))
    def test_revocation_and_close(self):
        self.controller.revoke(keys=[v.sha(self.keys["judge"])])
        with self.assertRaises(ValueError):self.controller.review_candidate(**self.a)
        self.controller.close()
        with self.assertRaises(ValueError):self.controller.review_candidate(**self.a)

if __name__=="__main__":unittest.main()
