import json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import selfdev_supervisor97 as s
class SupervisorTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.state=self.root/"state";self.state.mkdir()
        self.conf=self.root/"config.json";self.a=dict(format=s.FORMAT,enabled=True,repo=str(self.root/"repo"),state=str(self.state),profile="laptop",session_seconds=180,daily_seconds=360,cycles=1)
        self.write()
    def write(self):
        self.conf.write_text(json.dumps(self.a));self.conf.chmod(0o600)
    def promotion(self):
        import self_develop96 as d
        import self_evolve97 as e
        import project_patch71 as patchmod
        source=self.root/"source";source.mkdir()
        (source/"hardware.py").write_text("def value():\n    return 1\n")
        d.git(source,"init");d.git(source,"add","hardware.py")
        d.git(source,"-c","user.name=Fixture","-c","user.email=fixture@invalid","commit","-m","base")
        old=d.oid(source)
        base=self.state/"experimental-repo";d.make_clone(source,base)
        ident="a"*32;folder=self.state/"runs"/ident;folder.mkdir(parents=True)
        work=self.root/"work";d.make_clone(base,work)
        (work/"hardware.py").write_text("def value():\n    return 2\n")
        patch=patchmod.diff_for("hardware.py",b"def value():\n    return 1\n",
                                b"def value():\n    return 2\n").encode()
        report=dict(id=ident,policy="selfdev-v2-review-only",baseline=old,rollback_commit=old,
                    component="hardware.py",status="verified_candidate")
        receipt=e.prepare_promotion(base,work,self.state,folder,report,patch)
        e.promote(base,work,self.state,folder,report,patch,receipt_path=receipt)
        report.update(finished_at=101,waypoint_checkpoint=3)
        d.atomic(folder/"report.json",report)
        summary=dict(format="seth-development-status-v2",all_probes_passed=False,verified=1,
                     experimental_head=report["candidate_commit"])
        d.atomic(self.state/"summary.json",summary);d.atomic(self.state/"last.json",report)
        (self.state/"pending-promotion.json").unlink(missing_ok=True)
        return report,folder
    def test_budget_crash_reservation(self):
        first,why=s.reserve(self.state,self.a,1700000000);self.assertEqual(first["reserved_seconds"],180)
        self.assertEqual(s.reserve(self.state,self.a,1700000010)[1],"cooldown")
        second,why=s.reserve(self.state,self.a,1700000100);self.assertEqual(second["reserved_seconds"],360)
        self.assertEqual(s.reserve(self.state,self.a,1700000200)[1],"daily_budget")
    def test_new_day(self):
        s.reserve(self.state,self.a,1700000000)
        a,_=s.reserve(self.state,self.a,1700086400);self.assertEqual(a["reserved_seconds"],180)
    def test_corrupted_ledger(self):
        (self.state/"compute-budget.json").write_text('{"date":"garbage"}')
        with self.assertRaises((ValueError,KeyError)):s.reserve(self.state,self.a,1700000000)
    def test_config_scope_and_mode(self):
        self.assertEqual(s.config(self.conf),self.a)
        self.conf.chmod(0o644)
        with self.assertRaises(ValueError):s.config(self.conf)
        self.a["cycles"]=4;self.write()
        with self.assertRaises(ValueError):s.config(self.conf)
    def test_pause_and_revocation(self):
        self.assertTrue(s.authorized(self.conf,self.a,self.state))
        (self.state/"pause").touch();self.assertFalse(s.authorized(self.conf,self.a,self.state))
        (self.state/"pause").unlink();old=dict(self.a);self.a["enabled"]=False;self.write()
        self.assertFalse(s.authorized(self.conf,old,self.state));self.assertEqual(s.run(self.conf),0)
    def test_status_redacted(self):
        r=s.publish(self.state,"observing",child_observed=False)
        self.assertFalse(r["production_activated"]);self.assertFalse(r["live_inference"])
        self.assertNotIn(str(self.root),json.dumps(r))
    def test_partial_success_requires_fresh_matching_receipt(self):
        import self_develop96 as d
        ledger={"last_start":100}
        summary=dict(format="seth-development-status-v2",all_probes_passed=False,verified=1,experimental_head="a"*40)
        last=dict(policy="selfdev-v2-review-only",status="verified_candidate",finished_at=101,candidate_commit="a"*40,waypoint_checkpoint=3)
        d.atomic(self.state/"summary.json",summary);d.atomic(self.state/"last.json",last)
        phase,detail=s.session_outcome(self.state,ledger,2,"child_exit")
        self.assertEqual(phase,"awaiting_review");self.assertEqual(detail["last_verified_candidate"],"a"*40)
        last["finished_at"]=99;d.atomic(self.state/"last.json",last)
        self.assertEqual(s.session_outcome(self.state,ledger,2,"child_exit")[0],"blocked")
        last["finished_at"]=101;last["candidate_commit"]="b"*40;d.atomic(self.state/"last.json",last)
        self.assertEqual(s.session_outcome(self.state,ledger,2,"child_exit")[0],"blocked")
        self.assertEqual(s.session_outcome(self.state,ledger,2,"authorization_or_pause")[0],"paused")
    def test_valid_promotion_review_awaiting_review(self):
        report,folder=self.promotion()
        ledger={"last_start":100}
        phase,detail=s.session_outcome(self.state,ledger,2,"child_exit")
        self.assertEqual(phase,"awaiting_review")
        self.assertEqual(detail["last_verified_candidate"],report["candidate_commit"])
        self.assertNotIn("blocking_reason",detail)
        self.assertIsNone(s.verify_promotion_review(self.state,report))
    def test_missing_review_bundle_blocks(self):
        report,folder=self.promotion()
        (folder/"review-bundle.json").unlink()
        phase,detail=s.session_outcome(self.state,{"last_start":100},2,"child_exit")
        self.assertEqual(phase,"blocked")
        self.assertEqual(detail["blocking_reason"],"review bundle missing")
    def test_missing_review_receipt_blocks(self):
        report,folder=self.promotion()
        (folder/"review-receipt.json").unlink()
        phase,detail=s.session_outcome(self.state,{"last_start":100},2,"child_exit")
        self.assertEqual(phase,"blocked")
        self.assertEqual(detail["blocking_reason"],"review receipt missing")
    def test_tampered_receipt_blocks(self):
        report,folder=self.promotion()
        (folder/"review-receipt.json").write_text("{}")
        phase,detail=s.session_outcome(self.state,{"last_start":100},2,"child_exit")
        self.assertEqual(phase,"blocked")
        self.assertEqual(detail["blocking_reason"],"stale review receipt digest")
    def test_bundle_source_mismatch_blocks(self):
        report,folder=self.promotion()
        (self.state/"experimental-repo"/"hardware.py").write_text("def value():\n    return 3\n")
        phase,detail=s.session_outcome(self.state,{"last_start":100},2,"child_exit")
        self.assertEqual(phase,"blocked")
        self.assertIn("stale receipt file hashes",detail["blocking_reason"])
    def test_policy_requires_signed_blocks_unsigned_receipt(self):
        import self_develop96 as d
        import project_patch71 as patchmod
        report,folder=self.promotion()
        patchmod.policy_path(self.state/"experimental-repo").write_text(
            json.dumps({"format":patchmod.POLICY_FORMAT,"require_signed":True}))
        phase,detail=s.session_outcome(self.state,{"last_start":100},2,"child_exit")
        self.assertEqual(phase,"blocked")
        self.assertEqual(detail["blocking_reason"],
                         "unsigned receipt refused: signing policy requires signed receipt")
    def test_state_symlink(self):
        (self.state/"link").symlink_to(self.conf)
        with self.assertRaises(ValueError):s.usage(self.state)
if __name__=="__main__":unittest.main()
