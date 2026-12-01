"""Synthetic external gate and existing Perpetuity stage tests; no real repair."""
import io
import sys
import tempfile
import time
import unittest
import zipfile
import subprocess
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent/"perpetuity"))
import build
from perpetuity import verify as v
from perpetuity import synchrony_review as s


class SynchronyReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.now = int(time.time())
        self.judge, self.authority = (self.key(name) for name in ("judge", "authority"))
        self.deps = v.canon({"fixture": "dependency-lock"})
        self.migration = v.canon({"fixture": "preserve-state"})
        self.policy = dict(format=s.POLICY_FORMAT, parent="a"*40, parent_tree="b"*40,
            active_sequence=401, target="c"*64, authority=v.sha(self.authority),
            judge=v.sha(self.judge), model_sha256="d"*64,
            dependencies_sha256=v.sha(self.deps), migration_sha256=v.sha(self.migration),
            revoked_judges=[], channel="isolated-test")
        self.files = {"runtime.py": b"pass\n", "engine.py": b"pass\n"}
        self.raw, self.bundle = build.build(self.files, 402, "e"*40, "f"*40, self.now)
        self.q = dict(format=s.VERDICT_FORMAT,parent="a"*40,parent_tree="b"*40,
            commit="e"*40,tree="f"*40,patch_sha256="1"*64,plan_sha256="2"*64,
            scope=["engine.py"],structural_verified=True,package_verified=True,fixture_only=True,
            semantic_verified=True,bundle_size=len(self.bundle),
            production_authorized=False,manifest_sha256=v.sha(self.raw),bundle_sha256=v.sha(self.bundle),
            model_sha256="d"*64,dependencies_sha256=v.sha(self.deps),migration_sha256=v.sha(self.migration),
            sequence=402,public=dict(baseline=1,candidate=2,total=2),
            independent=dict(baseline=1,candidate=2,total=2),
            regressions=dict(passed=193,total=193),crash_frames=dict(passed=13,total=13),
            negative_controls=dict(passed=1,total=1),limits=["synthetic receipt; not actual behavior runs"])
    def key(self, name):
        path = self.root/name
        subprocess.run(["/usr/bin/openssl","genpkey","-algorithm","ED25519","-out",str(path)],check=True)
        return subprocess.check_output(["/usr/bin/openssl","pkey","-in",str(path),"-pubout"])
    def sign(self, raw, name="judge"):
        msg = self.root/"message"
        msg.write_bytes(raw)
        return subprocess.check_output(["/usr/bin/openssl","pkeyutl","-sign","-rawin",
                "-inkey",str(self.root/name),"-in",str(msg)])
    def check(self, q=None, **overrides):
        raw = v.canon(self.q if q is None else q)
        args = dict(policy=self.policy,manifest=self.raw,bundle=self.bundle,
            dependencies=self.deps,migration=self.migration,verdict=raw,
            verdict_signature=self.sign(raw),judge_public_key=self.judge,now=self.now)
        return s.checked_review(**(args|overrides))
    def test_exact_review_reproducible(self):
        self.assertEqual((self.raw,self.bundle),build.build(self.files,402,"e"*40,"f"*40,self.now))
        record=self.check()
        self.assertEqual(record["bundle_sha256"],v.sha(self.bundle))
        self.assertFalse(record["production_authorized"])
    def test_structural_only_and_failed_behavior_refused(self):
        for changes in ({"semantic_verified":False},{"structural_verified":False},
            {"package_verified":False},{"fixture_only":False},{"bundle_size":1},
            {"production_authorized":True},{"format":"naroth-independent-identity-v1"},
            {"format":"naroth-independent-package-v1"},
            {"public":{"baseline":2,"candidate":2,"total":2},
             "independent":{"baseline":2,"candidate":2,"total":2}},
            {"independent":{"baseline":1,"candidate":1,"total":2}},
            {"regressions":{"passed":192,"total":192}},{"crash_frames":{"passed":12,"total":13}},
            {"negative_controls":{"passed":0,"total":1}},{"scope":["../protected.py"]}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                self.check(self.q|changes)
    def test_signed_but_wrong_identity_refused(self):
        for field in ("parent","parent_tree","commit","tree","manifest_sha256",
                      "bundle_sha256","model_sha256","dependencies_sha256","migration_sha256"):
            with self.subTest(field=field),self.assertRaises(ValueError):
                self.check(self.q|{field:"0"*len(self.q[field])})
    def test_untrusted_authority_and_policy_refused(self):
        for changes in ({"judge_public_key":self.authority},{"verdict_signature":b"\0"*64},
            {"policy":self.policy|{"authority":self.policy["judge"]}},
            {"policy":self.policy|{"revoked_judges":[self.policy["judge"]]}},
            {"policy":self.policy|{"channel":"production"}},{"policy":self.policy|{"active_sequence":402}},
            {"migration":b"{}\n"},{"dependencies":b"{}\n"},{"bundle":self.bundle[:-1]},
            {"manifest":self.raw+b" "},{"now":self.now+31*86400}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                self.check(**changes)
    def test_archive_member_mismatch_even_with_consistent_outer_digest(self):
        out=io.BytesIO()
        with zipfile.ZipFile(out,"w") as z:
            z.writestr("runtime.py",b"pass\n")
            z.writestr("engine.py",b"evil\n")
        data=out.getvalue()
        m=v.parse(self.raw)
        m["bundle"].update(size=len(data),sha256=v.sha(data))
        raw=v.canon(m)
        with self.assertRaises(ValueError):
            self.check(self.q|{"manifest_sha256":v.sha(raw),"bundle_sha256":v.sha(data),"bundle_size":len(data)},
                       manifest=raw,bundle=data)
    def test_existing_stage_refusals_preserve_previous_slot(self):
        pub=self.root/"owner.pub"
        pub.write_bytes(self.authority)
        store=self.root/"store"
        (store/"slots").mkdir(parents=True)
        oldraw,oldbundle=build.build(self.files,401,"a"*40,"b"*40,self.now)
        old=v.stage(store,oldraw,self.sign(oldraw,"authority"),oldbundle,pub)
        v.set_pointer(store,"current",old.name)
        sig=self.sign(self.raw,"authority")
        with self.assertRaises(ValueError):
            v.stage(store,self.raw,sig,self.bundle[:-1],pub)
        from collections import namedtuple
        Usage=namedtuple("Usage","total used free")
        # stage() performs its disk guard before extraction.
        with patch.object(v.shutil,"disk_usage",return_value=Usage(1,1,0)):
            with self.assertRaises(ValueError):
                v.stage(store,self.raw,sig,self.bundle,pub)
        self.assertEqual(v.pointer(store,"current"),old.name)
        self.assertEqual(v.installed(store,old.name,pub)[1]["sequence"],401)
        staged=v.stage(store,self.raw,sig,self.bundle,pub)
        self.assertEqual(v.installed(store,staged.name,pub)[1]["sequence"],402)
        self.assertEqual(v.pointer(store,"current"),old.name)


if __name__ == "__main__":
    unittest.main()
