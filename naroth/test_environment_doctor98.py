import contextlib,io,json,os,shlex,tempfile,unittest
from pathlib import Path
import project_patch71 as patch
import environment_doctor98 as doctor

class EnvironmentDoctorTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.state=self.root/"state";self.state.mkdir(mode=0o700)
        base=self.state/"experimental-repo";base.mkdir(mode=0o700)
        self.policy=base/patch.POLICY_NAME
        self.policy.write_text(json.dumps({"format":patch.POLICY_FORMAT,"require_signed":True}))
        self.policy.chmod(0o600)
        self.key=self.root/"review.key";self.key.write_bytes(b"K"*32);self.key.chmod(0o600)
        self.docker=dict(present=True,path="/usr/bin/docker",version="Docker version 27.0.0")

    def snapshot(self):
        rows=[]
        for path in sorted(self.root.rglob("*")):
            rel=str(path.relative_to(self.root))
            if path.is_symlink():rows.append((rel,"symlink",os.readlink(path)))
            elif path.is_dir():rows.append((rel,"dir",path.stat().st_mode&0o777))
            else:rows.append((rel,"file",path.stat().st_mode&0o777,path.read_bytes()))
        return rows

    def checks(self,result):
        return {row["id"]:row for row in result["checks"]}

    def expected_gate_command(self):
        return "cd naroth && "+shlex.join(["python3","-B","quality_gate98.py",
                                           "--state",str(self.state.resolve())])

    def test_all_ok_path_and_read_only(self):
        before=self.snapshot()
        result=doctor.run_doctor(self.state,review_key=self.key,docker=self.docker)
        self.assertEqual(result["format"],doctor.FORMAT)
        self.assertEqual(result["status"],"ok")
        self.assertTrue(result["ok"])
        self.assertFalse(result["blocked"])
        self.assertTrue(result["read_only"])
        self.assertFalse(result["production_activated"])
        checks=self.checks(result)
        self.assertEqual(set(checks),{"python","posix","docker","signing_policy",
                                      "review_key","state_directory","test_suites"})
        for row in checks.values():
            self.assertIn(row["status"],("ok","warn","blocked"))
            self.assertTrue(row["summary"].endswith("."),row)
            self.assertTrue(row["next_step"].endswith("."),row)
            self.assertNotIn("\n",row["next_step"])
            self.assertEqual(len(row["next_step"].split(". ")),1,row)
        self.assertTrue(all(row["status"]=="ok" for row in checks.values()))
        self.assertIn("version",result["python"])
        self.assertTrue(result["python"]["audit_hooks"])
        self.assertTrue(result["posix"]["process_groups"])
        self.assertTrue(result["posix"]["resource"])
        self.assertEqual(result["docker"]["present"],True)
        self.assertEqual(result["docker"]["version"],"Docker version 27.0.0")
        self.assertEqual(result["signing_policy"]["exists"],True)
        self.assertEqual(result["signing_policy"]["valid"],True)
        self.assertEqual(result["signing_policy"]["require_signed"],True)
        self.assertEqual(result["review_key"]["provided"],True)
        self.assertEqual(result["review_key"]["readable"],True)
        self.assertEqual(result["review_key"]["safe"],True)
        self.assertIn(result["review_key"]["permission_status"],("safe","not_applicable"))
        self.assertEqual(result["state_directory"]["exists"],True)
        self.assertEqual(result["state_directory"]["writable"],True)
        self.assertEqual(result["available_suites"],["focused","targeted","wider","end_to_end"])
        self.assertEqual(result["unavailable_suites"],[])
        self.assertEqual([row["name"] for row in result["test_suites"]],
                         ["focused","targeted","wider","end_to_end"])
        self.assertTrue(all(row["available"] for row in result["test_suites"]))
        expected=self.expected_gate_command()
        self.assertEqual(result["recommended_command"],expected)
        self.assertEqual(result["recommended_next"],
                         f"Run the recommended first command: {expected}.")
        self.assertEqual(self.snapshot(),before)

        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            rc=doctor.main(["--state",str(self.state),"--review-key",str(self.key)])
        self.assertEqual(rc,0,out.getvalue())
        text=out.getvalue()
        self.assertIn("ENVIRONMENT_DOCTOR ",text)
        self.assertIn("CHECK docker [",text)
        self.assertIn("NEXT docker:",text)
        self.assertIn("SUITES focused, targeted, wider, end_to_end",text)
        self.assertIn("RECOMMENDED_COMMAND "+expected,text)
        self.assertIn("ENVIRONMENT_DOCTOR_JSON ",text)

    def test_missing_docker_path_warns_with_local_option(self):
        before=self.snapshot()
        result=doctor.run_doctor(self.state,review_key=self.key,
                                 docker=dict(present=False,path=None,version=None))
        checks=self.checks(result)
        self.assertEqual(checks["docker"]["status"],"warn")
        self.assertIn("not installed",checks["docker"]["summary"])
        self.assertIn("Docker",checks["docker"]["next_step"])
        self.assertIn("local runner",checks["docker"]["next_step"])
        self.assertIn("--local-runner",checks["docker"]["next_step"])
        self.assertEqual(result["docker"],dict(present=False,path=None,version=None))
        self.assertEqual(result["status"],"warn")
        self.assertFalse(result["ok"])
        self.assertFalse(result["blocked"])
        self.assertTrue(all(row["status"]=="ok" for key,row in checks.items() if key!="docker"))
        self.assertEqual(result["recommended_command"],self.expected_gate_command())
        self.assertEqual(self.snapshot(),before)

    @unittest.skipUnless(os.name=="posix","key permission check applies on POSIX")
    def test_bad_key_permission_is_blocked(self):
        self.key.chmod(0o644)
        before=self.snapshot()
        result=doctor.run_doctor(self.state,review_key=self.key,docker=self.docker)
        checks=self.checks(result)
        self.assertEqual(checks["review_key"]["status"],"blocked")
        self.assertIn("permissions too open",checks["review_key"]["summary"])
        self.assertIn("chmod 600",checks["review_key"]["next_step"])
        self.assertEqual(result["review_key"]["readable"],False)
        self.assertEqual(result["review_key"]["safe"],False)
        self.assertEqual(result["review_key"]["permission_status"],"too_open")
        self.assertEqual(result["status"],"blocked")
        self.assertTrue(result["blocked"])
        expected=f"chmod 600 {shlex.quote(str(self.key.resolve()))}"
        self.assertEqual(result["recommended_command"],expected)
        self.assertEqual(result["recommended_next"],
                         f"Run the recommended first command: {expected}.")
        self.assertEqual(self.snapshot(),before)
        self.assertEqual(self.key.stat().st_mode&0o777,0o644)

    @unittest.skipUnless(os.name=="posix","key permission check applies on POSIX")
    def test_group_key_permissions_blocked_and_safe_0600_accepted(self):
        expected_fix=f"chmod 600 {shlex.quote(str(self.key.resolve()))}"
        for mode in (0o640,0o620,0o660):
            with self.subTest(mode=oct(mode)):
                self.key.chmod(mode)
                before=self.snapshot()
                result=doctor.run_doctor(self.state,review_key=self.key,docker=self.docker)
                checks=self.checks(result)
                self.assertEqual(checks["review_key"]["status"],"blocked")
                self.assertIn("permissions too open",checks["review_key"]["summary"])
                self.assertEqual(result["review_key"]["reason"],
                                 "signing key permissions too open: group can read or write the key file")
                self.assertIn("group can read or write the key file",checks["review_key"]["summary"])
                self.assertIn("chmod 600",checks["review_key"]["next_step"])
                self.assertEqual(result["review_key"]["permission_status"],"too_open")
                self.assertFalse(result["review_key"]["readable"])
                self.assertFalse(result["review_key"]["safe"])
                self.assertEqual(result["status"],"blocked")
                self.assertTrue(result["blocked"])
                self.assertEqual(result["recommended_command"],expected_fix)
                self.assertEqual(self.snapshot(),before)
                self.assertEqual(self.key.stat().st_mode&0o777,mode)
        self.key.chmod(0o600)
        before=self.snapshot()
        result=doctor.run_doctor(self.state,review_key=self.key,docker=self.docker)
        checks=self.checks(result)
        self.assertEqual(checks["review_key"]["status"],"ok")
        self.assertEqual(result["review_key"]["permission_status"],"safe")
        self.assertTrue(result["review_key"]["readable"])
        self.assertTrue(result["review_key"]["safe"])
        self.assertIsNone(result["review_key"]["permission_reason"])
        self.assertEqual(result["status"],"ok")
        self.assertFalse(result["blocked"])
        self.assertEqual(result["recommended_command"],self.expected_gate_command())
        self.assertEqual(self.snapshot(),before)

    @unittest.skipUnless(os.name=="posix","key permission check applies on POSIX")
    def test_key_refusal_wording_for_group_and_other_bits(self):
        group_reason="signing key permissions too open: group can read or write the key file"
        other_reason="signing key permissions too open: other users can read or write the key file"
        for mode,expected in ((0o640,group_reason),(0o620,group_reason),(0o660,group_reason),
                              (0o604,other_reason),(0o602,other_reason),(0o644,other_reason)):
            with self.subTest(mode=oct(mode)):
                self.key.chmod(mode)
                result=doctor.run_doctor(self.state,review_key=self.key,docker=self.docker)
                check=self.checks(result)["review_key"]
                self.assertEqual(check["status"],"blocked")
                self.assertEqual(result["review_key"]["reason"],expected)
                self.assertIn(expected,check["summary"])
                self.assertIn("chmod 600",check["next_step"])
                self.assertEqual(result["recommended_command"],
                                 f"chmod 600 {shlex.quote(str(self.key.resolve()))}")
        self.key.chmod(0o600)

    @unittest.skipUnless(os.name=="posix","directory permission check applies on POSIX")
    def test_unwritable_state_is_blocked_and_not_modified(self):
        self.state.chmod(0o555)
        self.addCleanup(lambda:self.state.chmod(0o700) if self.state.exists() else None)
        before=self.snapshot()
        result=doctor.run_doctor(self.state,review_key=self.key,docker=self.docker)
        checks=self.checks(result)
        self.assertEqual(checks["state_directory"]["status"],"blocked")
        self.assertIn("not writable",checks["state_directory"]["summary"])
        self.assertIn("chmod u+rwx",checks["state_directory"]["next_step"])
        self.assertEqual(result["state_directory"]["writable"],False)
        self.assertEqual(result["status"],"blocked")
        self.assertTrue(result["blocked"])
        expected=f"chmod u+rwx {shlex.quote(str(self.state.resolve()))}"
        self.assertEqual(result["recommended_command"],expected)
        self.assertEqual(result["recommended_next"],
                         f"Run the recommended first command: {expected}.")
        self.assertEqual(self.snapshot(),before)
        self.assertEqual(self.state.stat().st_mode&0o777,0o555)

    @unittest.skipUnless(os.name=="posix","permission check applies on POSIX")
    def test_permissive_state_and_policy_modes_are_blocked(self):
        self.state.chmod(0o777)
        self.policy.chmod(0o666)
        result=doctor.run_doctor(self.state,review_key=self.key,docker=self.docker)
        checks=self.checks(result)
        self.assertEqual(checks["state_directory"]["status"],"blocked")
        self.assertIn("chmod 700",checks["state_directory"]["next_step"])
        self.assertEqual(checks["signing_policy"]["status"],"blocked")
        self.assertIn("chmod 600",checks["signing_policy"]["next_step"])
        self.assertEqual(result["status"],"blocked")
        self.assertTrue(result["blocked"])

if __name__=="__main__":unittest.main()
