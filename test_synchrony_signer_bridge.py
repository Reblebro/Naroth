"""Synthetic independent-key tests, not evidence of a natural runtime repair."""
import sys
import tempfile
import subprocess
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent/"perpetuity"))
import build
from perpetuity import verify as v, convergence_approval as a, synchrony_review as review
from perpetuity import synchrony_signer_bridge as s

class SignerBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.now=int(time.time())
        self.keys={name:self.key(name) for name in ("judge","decision","release")}
        self.dep=v.canon({"fixture":"deps"})
        self.mig=v.canon({"fixture":"migration"})
        self.parent,self.pb=build.build({"runtime.py":b"pass\n","engine.py":b"A=1\n"},
                                       401,"a"*40,"b"*40,self.now)
        self.raw,self.bundle=build.build({"runtime.py":b"pass\n","engine.py":b"A=2\n"},
                                        402,"c"*40,"d"*40,self.now)
        self.policy=dict(format=review.POLICY_FORMAT,parent="a"*40,parent_tree="b"*40,
            active_sequence=401,target=s.fixture_target(self.keys["release"],"f"*64),
            authority=v.sha(self.keys["decision"]),judge=v.sha(self.keys["judge"]),
            model_sha256="e"*64,dependencies_sha256=v.sha(self.dep),
            migration_sha256=v.sha(self.mig),revoked_judges=[],channel="isolated-test")
        self.anchor=dict(format="naroth-fixture-anchor-v1",instance="f"*64,
            release_key_sha256=v.sha(self.keys["release"]),parent_manifest_sha256=v.sha(self.parent),
            parent_bundle_sha256=v.sha(self.pb),sequence=401,fixture_only=True,production_authorized=False)
        self.q=dict(format=review.VERDICT_FORMAT,parent="a"*40,parent_tree="b"*40,
            candidate="c"*40,candidate_tree="d"*40,patch_sha256="1"*64,plan_sha256="2"*64,
            scope=["engine.py"],structural_verified=True,semantic_verified=True,production_authorized=False,
            manifest_sha256=v.sha(self.raw),bundle_sha256=v.sha(self.bundle),model_sha256="e"*64,
            dependencies_sha256=v.sha(self.dep),migration_sha256=v.sha(self.mig),sequence=402,
            baseline=dict(passed=1,total=2),candidate_result=dict(passed=2,total=2),
            regressions=dict(passed=193,total=193),crash_frames=dict(passed=13,total=13),
            negative_controls=dict(passed=1,total=1),limits=["synthetic test counts only"])
        self.verdict=v.canon(self.q)
        self.vsig=self.sign(self.verdict,"judge")
        self.record=review.checked_review(self.policy,self.raw,self.bundle,self.dep,self.mig,
                       self.verdict,self.vsig,self.keys["judge"],self.now)
        self.decision=v.canon(a.decision(self.record,"approved",self.now,self.now+60))
        self.dsig=self.sign(self.decision,"decision")
        self.psig=self.sign(self.parent,"release")
    def key(self,name):
        p=self.root/name
        subprocess.run(["/usr/bin/openssl","genpkey","-algorithm","ED25519","-out",str(p)],check=True)
        return subprocess.check_output(["/usr/bin/openssl","pkey","-in",str(p),"-pubout"])
    def sign(self,raw,name):
        p=self.root/"message"
        p.write_bytes(raw)
        return subprocess.check_output(["/usr/bin/openssl","pkeyutl","-sign","-rawin","-inkey",
                                        str(self.root/name),"-in",str(p)])
    def call(self,**changes):
        args=dict(policy=self.policy,anchor=self.anchor,parent_manifest=self.parent,
            parent_signature=self.psig,parent_bundle=self.pb,candidate_manifest=self.raw,
            candidate_bundle=self.bundle,dependencies=self.dep,migration=self.mig,verdict=self.verdict,
            verdict_signature=self.vsig,judge_public_key=self.keys["judge"],decision=self.decision,
            decision_signature=self.dsig,decision_public_key=self.keys["decision"],
            release_public_key=self.keys["release"],release_private_key=self.root/"release",
            revoked_decisions=set(),revoked_authorities=set(),now=self.now)
        return s.sign_transition(**(args|changes))
    def test_exact_signature_stages_without_activation(self):
        sig,receipt=self.call()
        key=self.root/"release.pub";key.write_bytes(self.keys["release"])
        store=self.root/"store";(store/"slots").mkdir(parents=True)
        parent=v.stage(store,self.parent,self.psig,self.pb,key)
        v.set_pointer(store,"current",parent.name)
        candidate=v.stage(store,self.raw,sig,self.bundle,key)
        self.assertEqual(v.installed(store,candidate.name,key)[1]["sequence"],402)
        self.assertEqual(v.pointer(store,"current"),parent.name)
        self.assertEqual(receipt["signature_sha256"],v.sha(sig))
        self.assertFalse(receipt["activated"])
    def test_invalid_inputs_never_call_release_sign(self):
        rejected=v.canon(a.decision(self.record,"rejected",self.now,self.now+60))
        wrong=v.canon(self.q|{"semantic_verified":False})
        changes=[{"decision":rejected,"decision_signature":self.sign(rejected,"decision")},
                 {"verdict":wrong,"verdict_signature":self.sign(wrong,"judge")},
                 {"now":self.now+60},{"revoked_decisions":{v.sha(self.decision)}},
                 {"revoked_authorities":{self.policy["authority"]}},
                 {"parent_bundle":self.pb+b"x"},{"parent_signature":b"\0"*64},
                 {"candidate_bundle":self.bundle+b"x"},{"decision_signature":b"\0"*64},
                 {"anchor":self.anchor|{"sequence":402}},{"anchor":self.anchor|{"fixture_only":False}},
                 {"policy":self.policy|{"target":"0"*64}},
                 {"release_private_key":self.root/"judge"}]
        original=subprocess.run
        def checked(*args,**kwargs):
            if "-sign" in args[0]:
                raise AssertionError("release signing attempted before successful gates")
            return original(*args,**kwargs)
        for change in changes:
            with self.subTest(change=tuple(change)),patch.object(s.subprocess,"run",side_effect=checked):
                with self.assertRaises(ValueError):self.call(**change)
    def test_reused_authority_key_refused(self):
        with self.assertRaises(ValueError):
            self.call(policy=self.policy|{"authority":v.sha(self.keys["release"])})
    def test_second_transition_requires_new_anchor(self):
        with self.assertRaises(ValueError):
            self.call(anchor=self.anchor|{"sequence":402,"parent_manifest_sha256":v.sha(self.raw),
                                         "parent_bundle_sha256":v.sha(self.bundle)})

if __name__=="__main__":unittest.main()
