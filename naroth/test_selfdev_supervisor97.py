import contextlib,io,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import selfdev_evidence97 as evidence
import selfdev_supervisor97 as s
class SupervisorTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.state=self.root/"state";self.state.mkdir()
        self.conf=self.root/"config.json";self.a=dict(format=s.FORMAT,enabled=True,repo=str(self.root/"repo"),state=str(self.state),profile="laptop",session_seconds=180,daily_seconds=360,cycles=1)
        self.write()
    def write(self):
        self.conf.write_text(json.dumps(self.a));self.conf.chmod(0o600)
    def promotion(self,strict=False,key_file=False,key_kind=None):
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
        selected_kind=key_kind if key_kind is not None else ("ed25519" if strict else "hmac")
        key=None;public_key=None
        if key_file:
            key=self.root/"signing.key"
            if selected_kind=="ed25519":
                import ed25519_98 as ed25519
                ed25519.write_private_key(key,seed=b"S"*32)
                public_key=ed25519.public_key_path(key)
            else:
                key.write_bytes(b"naroth-supervisor-test-key");key.chmod(0o600)
        if strict:
            patchmod.policy_path(base).write_text(json.dumps({"format":patchmod.POLICY_FORMAT,
                                                              "require_signed":True}))
        report=dict(id=ident,policy="selfdev-v2-review-only",baseline=old,rollback_commit=old,
                    component="hardware.py",status="verified_candidate")
        receipt=e.prepare_promotion(base,work,self.state,folder,report,patch,key_path=key)
        e.promote(base,work,self.state,folder,report,patch,receipt_path=receipt,
                  key_path=key,require_signed=strict)
        report.update(finished_at=2_000_000_000,waypoint_checkpoint=3)
        report["evidence_bundle"]=evidence.write_bundle(self.state,report,folder,key_path=key,require_signed=strict)
        d.atomic(folder/"report.json",report)
        summary=dict(format="seth-development-status-v2",all_probes_passed=False,verified=1,
                     experimental_head=report["candidate_commit"])
        d.atomic(self.state/"summary.json",summary);d.atomic(self.state/"last.json",report)
        (self.state/"pending-promotion.json").unlink(missing_ok=True)
        if key_file and key_kind=="ed25519":return report,folder,key,public_key
        return (report,folder,key) if key_file else (report,folder)
    def run_cli(self,key_path=None,local_runner=False,public_key_path=None,verify_only=False,docker_error=None):
        self.a["repo"]=str(self.root/"source");self.write()
        class Proc:
            def poll(self):return 2
            def wait(self,timeout=None):return 2
        argv=["--config",str(self.conf)]
        if key_path is not None:argv += ["--review-key",str(key_path)]
        if public_key_path is not None:argv += ["--public-key",str(public_key_path)]
        if verify_only:argv += ["--verify-only"]
        if local_runner:argv += ["--local-runner"]
        real_popen=s.subprocess.Popen;calls=[];envs=[];fd_sets=[];fd_contents=[]
        def fake_popen(cmd,*args,**kwargs):
            if cmd and cmd[0]=="git":return real_popen(cmd,*args,**kwargs)
            passed=tuple(kwargs.get("pass_fds") or ())
            contents={}
            for fd in passed:
                try:
                    contents[fd]=(os.fstat(fd).st_mode,os.pread(fd,4096,0))
                except OSError as exc:
                    contents[fd]=("error",str(exc))
            calls.append(cmd);envs.append(dict(kwargs.get("env") or {}))
            fd_sets.append(passed);fd_contents.append(contents);return Proc()
        image_patch=(patch.object(s.d,"image_id",return_value="sha256:"+"a"*64) if docker_error is None
                     else patch.object(s.d,"image_id",side_effect=docker_error))
        out=io.StringIO()
        with image_patch, patch.object(s.subprocess,"Popen",side_effect=fake_popen), \
             contextlib.redirect_stdout(out):
            rc=s.main(argv)
        self.popen_envs=envs;self.popen_pass_fds=fd_sets;self.popen_fd_contents=fd_contents
        self.last_stdout=out.getvalue()
        status=json.loads((self.state/"supervisor-status.json").read_text())
        return rc,calls,status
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
        last=dict(id="c"*32,policy="selfdev-v2-review-only",baseline="b"*40,status="verified_candidate",finished_at=101,candidate_commit="a"*40,waypoint_checkpoint=3)
        d.atomic(self.state/"summary.json",summary);d.atomic(self.state/"last.json",last)
        evidence.write_bundle(self.state,last)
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
    def test_evidence_chain_valid_awaiting_review(self):
        report,folder=self.promotion()
        result=evidence.verify_bundle(evidence.bundle_path(self.state,report["id"]))
        self.assertTrue(result["valid"])
        self.assertEqual(result["chain_status"],"valid")
        phase,detail=s.session_outcome(self.state,{"last_start":100},2,"child_exit")
        self.assertEqual(phase,"awaiting_review")
        self.assertEqual(detail["last_verified_candidate"],report["candidate_commit"])
        self.assertNotIn("blocking_reason",detail)
    def test_evidence_chain_missing_blocks(self):
        report,folder=self.promotion()
        evidence.bundle_path(self.state,report["id"]).unlink()
        phase,detail=s.session_outcome(self.state,{"last_start":100},2,"child_exit")
        self.assertEqual(phase,"blocked")
        self.assertEqual(detail["blocking_reason"],"evidence chain missing")
    def test_evidence_chain_broken_link_blocks(self):
        import self_develop96 as d
        report,folder=self.promotion()
        path=evidence.bundle_path(self.state,report["id"])
        bundle=d.load(path)
        bundle.update(previous_session_id="0"*32,previous_record_id="0"*32,
                      previous_bundle_sha256="0"*64,previous_record_sha256="0"*64,
                      chain_index=1)
        bundle["bundle_sha256"]=evidence.bundle_sha256(bundle)
        d.atomic(path,bundle)
        phase,detail=s.session_outcome(self.state,{"last_start":100},2,"child_exit")
        self.assertEqual(phase,"blocked")
        self.assertTrue(detail["blocking_reason"].startswith("evidence chain broken:"))
        self.assertIn("previous bundle missing",detail["blocking_reason"])
    def test_evidence_chain_tampered_record_blocks(self):
        import self_develop96 as d
        report,folder=self.promotion()
        path=evidence.bundle_path(self.state,report["id"])
        bundle=d.load(path)
        bundle["status"]="forged"
        path.write_text(json.dumps(bundle,sort_keys=True))
        phase,detail=s.session_outcome(self.state,{"last_start":100},2,"child_exit")
        self.assertEqual(phase,"blocked")
        self.assertTrue(detail["blocking_reason"].startswith("evidence chain tampered or invalid:"))
        self.assertIn("bundle digest mismatch",detail["blocking_reason"])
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
    def test_signed_evidence_chain_refused_without_key_under_strict_policy(self):
        report,folder,key=self.promotion(strict=True,key_file=True)
        reason=s.verify_evidence_chain(self.state,report,key_path=None)
        self.assertIsNotNone(reason)
        self.assertTrue(reason.startswith("evidence chain signature verification refused:"))
        self.assertIn("no review key",reason)
        phase,detail=s.session_outcome(self.state,{"last_start":100},2,"child_exit")
        self.assertEqual(phase,"blocked")
        phase,detail=s.session_outcome(self.state,{"last_start":100},2,"child_exit",key_path=key)
        self.assertEqual(phase,"awaiting_review")
        self.assertNotIn("blocking_reason",detail)
    def test_published_status_shows_keyed_valid_evidence_chain(self):
        report,folder,key=self.promotion(strict=True,key_file=True)
        rc,popen,status=self.run_cli(key)
        self.assertEqual(rc,0)
        self.assertEqual(status["phase"],"awaiting_review")
        for view in (status,status["evidence_chain"]):
            self.assertEqual(view["signature_status"],"valid")
            self.assertIs(view["keyed"],True)
            self.assertIs(view["unkeyed"],False)
            self.assertIsNone(view["unkeyed_notice"])
            self.assertIsNone(view["notice"])
            self.assertEqual(view["chain_length"],1)
            self.assertEqual(view["final_state"]["session_id"],report["id"])
            self.assertEqual(view["final_state"]["record_type"],"session")
            self.assertEqual(view["final_state"]["final_commit"],report["candidate_commit"])
    def test_published_status_shows_unkeyed_evidence_chain_notice(self):
        report,folder=self.promotion()
        rc,popen,status=self.run_cli(None)
        self.assertEqual(rc,0)
        self.assertEqual(status["phase"],"awaiting_review")
        for view in (status,status["evidence_chain"]):
            self.assertEqual(view["signature_status"],"unkeyed")
            self.assertIs(view["keyed"],False)
            self.assertIs(view["unkeyed"],True)
            self.assertIn("unkeyed",view["unkeyed_notice"])
            self.assertIn("unkeyed",view["notice"])
            self.assertEqual(view["chain_length"],1)
            self.assertEqual(view["final_state"]["session_id"],report["id"])
    def test_published_status_blocked_handoff_shows_exact_reason(self):
        import self_develop96 as d
        report,folder,key=self.promotion(strict=True,key_file=True)
        path=evidence.bundle_path(self.state,report["id"])
        bundle=d.load(path)
        bundle["status"]="forged"
        bundle["bundle_sha256"]=evidence.bundle_sha256(bundle)
        d.atomic(path,bundle)
        rc,popen,status=self.run_cli(key)
        self.assertEqual(rc,2)
        self.assertEqual(status["phase"],"blocked")
        expected="evidence chain signature verification refused: evidence record signature mismatch"
        self.assertEqual(status["reason"],expected)
        self.assertEqual(status["signature_status"],"mismatch")
        self.assertIs(status["keyed"],True)
        self.assertEqual(status["evidence_chain"]["signature_status"],"mismatch")
        self.assertEqual(status["evidence_chain"]["keyed"],True)
        self.assertIsNone(status["evidence_chain"]["unkeyed_notice"])
    def test_published_status_contains_no_key_path_or_key_bytes(self):
        report,folder,key=self.promotion(strict=True,key_file=True)
        rc,popen,status=self.run_cli(key)
        self.assertEqual(rc,0)
        self.assertEqual(status["phase"],"awaiting_review")
        dumped=json.dumps(status,sort_keys=True)
        raw=key.read_bytes()
        self.assertNotIn(str(key),dumped)
        self.assertNotIn(str(key.parent),dumped)
        self.assertNotIn(key.name,dumped)
        self.assertNotIn(raw.hex(),dumped)
        self.assertNotIn(raw.decode("utf-8"),dumped)
    def assert_unavailable_status(self,status):
        self.assertEqual(status["signature_status"],"unavailable")
        self.assertEqual(status["evidence_chain"]["signature_status"],"unavailable")
        self.assertEqual(status["chain_length"],0)
        self.assertEqual(status["evidence_chain"]["chain_length"],0)
        self.assertEqual(status["evidence_reason"],s.EVIDENCE_NOT_CHECKED_REASON)
        self.assertEqual(status["evidence_chain"]["reason"],s.EVIDENCE_NOT_CHECKED_REASON)
        self.assertIs(status["keyed"],False)
        self.assertIs(status["unkeyed"],False)
        self.assertIsNone(status["final_state"])
        self.assertIsNone(status["evidence_chain"]["final_state"])
        self.assertIsNone(status["unkeyed_notice"])
        self.assertIsNone(status["evidence_chain"]["unkeyed_notice"])
    def assert_no_key_material(self,status,key):
        dumped=json.dumps(status,sort_keys=True)
        raw=key.read_bytes()
        self.assertNotIn(str(key),dumped)
        self.assertNotIn(str(key.parent),dumped)
        self.assertNotIn(key.name,dumped)
        self.assertNotIn(raw.hex(),dumped)
        self.assertNotIn(raw.decode("utf-8"),dumped)
    def test_published_status_promotion_review_failure_shows_unavailable_marker(self):
        report,folder,key=self.promotion(strict=True,key_file=True)
        (folder/"review-bundle.json").unlink()
        rc,popen,status=self.run_cli(key)
        self.assertEqual(rc,2)
        self.assertEqual(status["phase"],"blocked")
        self.assertEqual(status["reason"],"review bundle missing")
        self.assert_unavailable_status(status)
        self.assert_no_key_material(status,key)
    def test_published_status_other_early_block_shows_unavailable_marker(self):
        report,folder,key=self.promotion(strict=True,key_file=True)
        (self.state/"summary.json").write_text("{}")
        rc,popen,status=self.run_cli(key)
        self.assertEqual(rc,2)
        self.assertEqual(status["phase"],"blocked")
        self.assertEqual(status["reason"],"child_exit")
        self.assert_unavailable_status(status)
        self.assert_no_key_material(status,key)
    def test_published_status_preflight_block_shows_unavailable_marker(self):
        report,folder,key=self.promotion(strict=True,key_file=True)
        missing=self.root/"missing.key"
        rc,popen,status=self.run_cli(missing)
        self.assertEqual(rc,2)
        self.assertEqual(popen,[])
        self.assertEqual(status["phase"],"blocked")
        self.assertEqual(status["reason"],"signing key unreadable")
        self.assert_unavailable_status(status)
        dumped=json.dumps(status,sort_keys=True)
        self.assertNotIn(str(missing),dumped)
        self.assertNotIn(missing.name,dumped)
        self.assertNotIn(str(key),dumped)
        self.assertNotIn(key.read_bytes().hex(),dumped)
    def test_published_status_verified_chain_keeps_real_state(self):
        report,folder,key=self.promotion(strict=True,key_file=True)
        rc,popen,status=self.run_cli(key)
        self.assertEqual(rc,0)
        self.assertEqual(status["phase"],"awaiting_review")
        self.assertEqual(status["signature_status"],"valid")
        self.assertEqual(status["evidence_chain"]["signature_status"],"valid")
        self.assertIsNone(status["evidence_reason"])
        self.assertIsNone(status["evidence_chain"]["reason"])
        self.assertEqual(status["chain_length"],1)
        self.assertEqual(status["final_state"]["session_id"],report["id"])
        self.assert_no_key_material(status,key)
    def test_cli_local_runner_flag_publishes_weaker_isolation(self):
        report,folder,key=self.promotion(strict=True,key_file=True)
        rc,popen,status=self.run_cli(key,local_runner=True)
        self.assertEqual(rc,0)
        self.assertEqual(status["phase"],"awaiting_review")
        self.assertIn("--local-runner",popen[0])
        self.assertEqual(status["isolation"],"local_subprocess")
        self.assertIn("local_subprocess",status["isolation_notice"])
        self.assertIn("weaker than a container",status["isolation_notice"])
        self.assertNotIn(str(key),json.dumps(status))
    def test_cli_valid_key_strict_policy_passes_verification(self):
        report,folder,key=self.promotion(strict=True,key_file=True)
        rc,popen,status=self.run_cli(key)
        self.assertEqual(rc,0);self.assertEqual(status["phase"],"awaiting_review")
        self.assertEqual(status["last_verified_candidate"],report["candidate_commit"])
        self.assertEqual(len(popen),1)
        cmd=popen[0]
        self.assertNotIn("--review-key",cmd)
        self.assertNotIn(str(key),cmd)
        env=self.popen_envs[-1]
        self.assertNotIn("NAROTH_REVIEW_KEY_PATH",env)
        self.assertNotIn(str(key),json.dumps(env))
        self.assertIn(s.d.REVIEW_KEY_FD_ENV,env)
        self.assertIn(int(env[s.d.REVIEW_KEY_FD_ENV]),self.popen_pass_fds[-1])
        raw=key.read_bytes()
        self.assertNotIn(raw.hex(),json.dumps(env))
        self.assertNotIn(raw.decode("utf-8"),json.dumps(env))
        dumped=json.dumps(status)
        self.assertNotIn(str(key),dumped)
        self.assertNotIn(raw.hex(),dumped)
        self.assertNotIn(raw.decode("utf-8"),dumped)
    def test_cli_docker_preflight_uses_container_path(self):
        report,folder,key,pub=self.promotion(strict=True,key_file=True,key_kind="ed25519")
        rc,popen,status=self.run_cli(key)
        self.assertEqual(rc,0,status)
        self.assertNotIn("--local-runner",popen[0])
        self.assertEqual(popen[0][popen[0].index("--isolation")+1],"docker")
        self.assertEqual(status["isolation"],"docker")
        self.assertIsNone(status["isolation_notice"])
        self.assertNotIn("isolation_fallback",status)
        self.assertNotIn("isolation_fallback_reason",status)
    def test_cli_missing_docker_daemon_falls_back_to_local_runner_with_clear_notice(self):
        import subprocess
        report,folder,key,pub=self.promotion(strict=True,key_file=True,key_kind="ed25519")
        error=subprocess.CalledProcessError(1,["docker","image","inspect"])
        rc,popen,status=self.run_cli(key,docker_error=error)
        self.assertEqual(rc,0,status)
        self.assertIn("--local-runner",popen[0])
        self.assertEqual(status["isolation"],"local_subprocess")
        self.assertEqual(status["isolation_notice"],s.d.LOCAL_ISOLATION_NOTICE)
        self.assertIn("weaker than a container",status["isolation_notice"])
        self.assertIs(status["isolation_fallback"],True)
        self.assertIn("Docker daemon did not answer",status["isolation_fallback_reason"])
        self.assertIn("SUPERVISOR_ISOLATION_FALLBACK",self.last_stdout)
        self.assertIn("local_subprocess",self.last_stdout)
        self.assertIn("weaker than a container",self.last_stdout)
        self.assertNotIn(str(key),self.last_stdout)
        self.assertNotIn(str(key),json.dumps(status))
    def test_cli_key_arrives_on_inherited_descriptor_without_path_in_environment(self):
        import ed25519_98 as ed25519
        report,folder,key,pub=self.promotion(strict=True,key_file=True,key_kind="ed25519")
        rc,popen,status=self.run_cli(key)
        self.assertEqual(rc,0,status)
        env=self.popen_envs[-1]
        self.assertNotIn("NAROTH_REVIEW_KEY_PATH",env)
        self.assertNotIn(str(key),json.dumps(env))
        self.assertNotIn(str(key),json.dumps(popen[0]))
        self.assertIn(s.d.REVIEW_KEY_FD_ENV,env)
        fd=int(env[s.d.REVIEW_KEY_FD_ENV])
        self.assertIn(fd,self.popen_pass_fds[-1])
        info,data=self.popen_fd_contents[-1][fd]
        self.assertEqual(data,key.read_bytes())
        self.assertEqual(info&0o777,0o600)
        self.assertEqual(env.get(s.d.REVIEW_KEY_ALGORITHM_ENV),"ed25519")
        self.assertNotIn(key.read_bytes().hex(),json.dumps(env))
        self.assertNotIn(key.read_bytes().decode("utf-8"),json.dumps(env))
    def test_inherited_fd_key_reader_enforces_mode_and_does_not_need_path(self):
        import ed25519_98 as ed25519
        import project_patch71 as patchmod
        key=self.root/"fd.key";ed25519.write_private_key(key,seed=b"F"*32)
        fd=os.open(key,os.O_RDONLY)
        try:
            material=patchmod.read_key_material("/proc/self/fd/"+str(fd),for_signing=False)
            self.assertTrue(material["ok"],material)
            self.assertEqual(material["algorithm"],"ed25519")
            self.assertEqual(material["seed"],b"F"*32)
            self.assertIsNone(material["source"])
            key.chmod(0o644)
            material=patchmod.read_key_material("/proc/self/fd/"+str(fd),for_signing=False)
            self.assertFalse(material["ok"])
            self.assertEqual(material["reason"],
                             "signing key permissions too open: other users can read or write the key file")
        finally:os.close(fd)
    def test_cli_no_key_strict_policy_blocks(self):
        self.promotion(strict=True,key_file=True)
        rc,popen,status=self.run_cli(None)
        self.assertEqual(rc,2);self.assertEqual(status["phase"],"blocked")
        self.assertEqual(status["reason"],s.STRICT_KEY_REQUIRED)
        self.assertEqual(popen,[])
    def test_cli_unreadable_key_blocks(self):
        report,folder,key=self.promotion(strict=True,key_file=True)
        rc,popen,status=self.run_cli(self.root/"missing.key")
        self.assertEqual(rc,2);self.assertEqual(status["phase"],"blocked")
        self.assertEqual(status["reason"],"signing key unreadable")
        self.assertEqual(popen,[])
        key.chmod(0o000)
        rc,popen,status=self.run_cli(key)
        self.assertEqual(rc,2);self.assertEqual(status["phase"],"blocked")
        self.assertEqual(status["reason"],"signing key unreadable")
        self.assertEqual(popen,[])
    def test_cli_unsafe_key_permissions_block(self):
        report,folder,key=self.promotion(strict=True,key_file=True)
        key.chmod(0o644)
        rc,popen,status=self.run_cli(key)
        self.assertEqual(rc,2);self.assertEqual(status["phase"],"blocked")
        self.assertEqual(status["reason"],
                         "signing key permissions too open: other users can read or write the key file")
        self.assertEqual(popen,[])
    def test_state_symlink(self):
        (self.state/"link").symlink_to(self.conf)
        with self.assertRaises(ValueError):s.usage(self.state)
    def test_usage_tolerates_receipt_removed_during_scan(self):
        import self_develop96 as d
        d.atomic(self.state/"last.json",{"format":"usage-race-test"})
        baseline=s.usage(self.state)
        receipt=self.state/".receipt-racing"
        receipt.write_text("temporary atomic receipt")
        real_walk=os.walk;removed=[]
        def racing_walk(root,*args,**kwargs):
            for base,dirs,files in real_walk(root,*args,**kwargs):
                names=list(files)
                if Path(base)==self.state and receipt.name in names:
                    receipt.unlink()
                    removed.append(receipt.name)
                yield base,dirs,names
        with patch.object(s.os,"walk",side_effect=racing_walk):
            measured=s.usage(self.state)
        self.assertEqual(removed,[".receipt-racing"])
        self.assertEqual(measured,baseline)
    def test_ed25519_status_reports_algorithm_key_id_and_public_key_verifies(self):
        import hashlib,ed25519_98 as ed25519
        report,folder,priv,pub=self.promotion(strict=True,key_file=True,key_kind="ed25519")
        expected=hashlib.sha256(ed25519.public_from_seed(b"S"*32)).hexdigest()
        receipt=json.loads((folder/"review-receipt.json").read_text())
        self.assertEqual(receipt["signature_algorithm"],"ed25519")
        self.assertEqual(receipt["key_id"],expected)
        self.assertEqual(len(receipt["signature"]),128)
        bundle=json.loads((self.state/"evidence"/(report["id"]+".json")).read_text())
        self.assertEqual(bundle["signature_algorithm"],"ed25519")
        self.assertEqual(bundle["key_id"],expected)
        self.assertEqual(len(bundle["signature"]),128)
        self.assertIsNone(s.verify_promotion_review(self.state,report,public_key_path=pub))
        self.assertIsNone(s.verify_evidence_chain(self.state,report,public_key_path=pub))
        phase,summary=s.session_outcome(self.state,{"last_start":0},2,"child_exit",public_key_path=pub)
        self.assertEqual(phase,"awaiting_review")
        self.assertEqual(summary["signature_status"],"valid")
        self.assertTrue(summary["keyed"]);self.assertFalse(summary["unkeyed"])
        self.assertEqual(summary["signature_algorithm"],"ed25519")
        self.assertEqual(summary["key_id"],expected)
        rc,popen,status=self.run_cli(priv)
        self.assertEqual(rc,0)
        self.assertEqual(status["phase"],"awaiting_review")
        self.assertEqual(status["signature_status"],"valid")
        self.assertTrue(status["keyed"]);self.assertFalse(status["unkeyed"])
        self.assertEqual(status["signature_algorithm"],"ed25519")
        self.assertEqual(status["key_id"],expected)
    def test_strict_ed25519_session_produces_signed_receipt_and_bundle(self):
        import hashlib,ed25519_98 as ed25519
        report,folder,priv,pub=self.promotion(strict=True,key_file=True,key_kind="ed25519")
        expected=hashlib.sha256(ed25519.public_from_seed(b"S"*32)).hexdigest()
        rc,popen,status=self.run_cli(priv)
        self.assertEqual(rc,0);self.assertEqual(status["phase"],"awaiting_review")
        receipt=json.loads((folder/"review-receipt.json").read_text())
        bundle=json.loads((self.state/"evidence"/(report["id"]+".json")).read_text())
        self.assertEqual(receipt["signature_algorithm"],"ed25519")
        self.assertEqual(receipt["key_id"],expected)
        self.assertEqual(bundle["signature_algorithm"],"ed25519")
        self.assertEqual(bundle["key_id"],expected)
        self.assertEqual(status["signature_algorithm"],"ed25519")
        self.assertEqual(status["key_id"],expected)
        self.assertEqual(status["evidence_chain"]["signature_algorithm"],"ed25519")
        self.assertEqual(status["evidence_chain"]["key_id"],expected)
        env=self.popen_envs[-1]
        self.assertNotIn("NAROTH_REVIEW_KEY_PATH",env)
        self.assertNotIn(str(priv),json.dumps(env))
        self.assertIn(int(env[s.d.REVIEW_KEY_FD_ENV]),self.popen_pass_fds[-1])
    def test_verify_only_public_key_verifies_chain_and_refuses_to_sign(self):
        import hashlib,ed25519_98 as ed25519
        report,folder,priv,pub=self.promotion(strict=True,key_file=True,key_kind="ed25519")
        expected=hashlib.sha256(ed25519.public_from_seed(b"S"*32)).hexdigest()
        rc,popen,status=self.run_cli(None,public_key_path=pub,verify_only=True)
        self.assertEqual(rc,0,status);self.assertEqual(popen,[])
        self.assertEqual(status["phase"],"awaiting_review")
        self.assertIs(status["verify_only"],True)
        self.assertIs(status["signing_refused"],True)
        self.assertEqual(status["signature_status"],"valid")
        self.assertTrue(status["keyed"]);self.assertFalse(status["unkeyed"])
        self.assertEqual(status["signature_algorithm"],"ed25519")
        self.assertEqual(status["key_id"],expected)
        self.assertNotIn(str(priv),json.dumps(status))
        self.assertNotIn(priv.read_bytes().hex(),json.dumps(status))
        # Public key alone also selects verify-only without the explicit flag.
        rc,popen,status=self.run_cli(None,public_key_path=pub)
        self.assertEqual(rc,0,status);self.assertEqual(popen,[])
        self.assertIs(status["verify_only"],True)
        self.assertEqual(status["signature_status"],"valid")
    def test_verify_only_refuses_to_start_signing_session_without_evidence(self):
        import self_develop96 as d
        import self_evolve97 as e
        import project_patch71 as patchmod
        source=self.root/"source";source.mkdir()
        (source/"hardware.py").write_text("def value():\n    return 1\n")
        d.git(source,"init");d.git(source,"add","hardware.py")
        d.git(source,"-c","user.name=Fixture","-c","user.email=fixture@invalid","commit","-m","base")
        base=self.state/"experimental-repo";d.make_clone(source,base)
        patchmod.policy_path(base).write_text(json.dumps({"format":patchmod.POLICY_FORMAT,"require_signed":True}))
        import ed25519_98 as ed25519
        ed25519.write_public_key_beside(self.root/"fresh.key",ed25519.public_from_seed(b"T"*32))
        pub=ed25519.public_key_path(self.root/"fresh.key")
        rc,popen,status=self.run_cli(None,public_key_path=pub,verify_only=True)
        self.assertEqual(rc,2,status);self.assertEqual(popen,[])
        self.assertEqual(status["phase"],"blocked")
        self.assertEqual(status["reason"],s.VERIFY_ONLY_NO_SESSION)
        self.assertIs(status["verify_only"],True)
        self.assertIs(status["signing_refused"],True)
    def test_strict_policy_refuses_hmac_shared_secret_key(self):
        report,folder,key=self.promotion(strict=True,key_file=True,key_kind="hmac")
        # Older HMAC-signed evidence still verifies with the same key file.
        self.assertIsNone(s.verify_evidence_chain(self.state,report,key_path=key))
        rc,popen,status=self.run_cli(key)
        self.assertEqual(rc,2,status);self.assertEqual(popen,[])
        self.assertEqual(status["phase"],"blocked")
        self.assertEqual(status["reason"],s.STRICT_SHARED_KEY_REFUSED)
        self.assertNotIn(str(key),json.dumps(status))
    def test_ed25519_loose_key_permissions_refused(self):
        report,folder,priv,pub=self.promotion(strict=True,key_file=True,key_kind="ed25519")
        priv.chmod(0o644)
        rc,popen,status=self.run_cli(priv)
        self.assertEqual(rc,2,status);self.assertEqual(popen,[])
        self.assertEqual(status["phase"],"blocked")
        self.assertEqual(status["reason"],
                         "signing key permissions too open: other users can read or write the key file")
        priv.chmod(0o640)
        rc,popen,status=self.run_cli(priv)
        self.assertEqual(rc,2,status);self.assertEqual(popen,[])
        self.assertEqual(status["reason"],
                         "signing key permissions too open: group can read or write the key file")
        priv.chmod(0o400)
        rc,popen,status=self.run_cli(priv)
        self.assertEqual(rc,2,status);self.assertEqual(popen,[])
        self.assertEqual(status["reason"],"signing key permissions must be 0600")
    def test_key_path_absent_from_audit_and_child_command_line(self):
        report,folder,priv,pub=self.promotion(strict=True,key_file=True,key_kind="ed25519")
        rc,popen,status=self.run_cli(priv)
        self.assertEqual(rc,0,status)
        self.assertEqual(len(popen),1)
        cmd_text=json.dumps(popen[0])
        self.assertNotIn(str(priv),cmd_text)
        self.assertNotIn("--review-key",popen[0])
        raw=priv.read_bytes()
        self.assertNotIn(raw.hex(),json.dumps(status))
        self.assertNotIn(raw.decode("utf-8"),json.dumps(status))
        self.assertNotIn(raw.hex(),json.dumps(self.popen_envs[-1]))
        self.assertNotIn(raw.decode("utf-8"),json.dumps(self.popen_envs[-1]))
        for path in self.state.rglob("*"):
            if not path.is_file() or path.suffix not in (".json",".jsonl",".log"):
                continue
            text=path.read_text(errors="ignore")
            self.assertNotIn(str(priv),text,str(path))
            self.assertNotIn(raw.hex(),text,str(path))
            self.assertNotIn(raw.decode("utf-8"),text,str(path))
if __name__=="__main__":unittest.main()
