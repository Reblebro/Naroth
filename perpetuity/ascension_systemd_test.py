"""Real temporary user unit; does not enable or alter any existing user unit."""
import os,subprocess,sys,time,unittest
from pathlib import Path
from test_perpetuity import Integration
import verify as v
class UnitTest(Integration):
    def test_unit(self):
        subprocess.run(["systemctl","--user","show-environment"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
        self.install();unit="naroth-ascension-fixture-"+str(os.getpid())+".service"
        control=self.root/"control";unitdir=Path(os.environ["XDG_RUNTIME_DIR"])/"systemd/user";unitdir.mkdir(parents=True,exist_ok=True)
        target=unitdir/unit
        def sysctl(*args):return subprocess.check_output(["systemctl","--user",*args],text=True).strip()
        try:
            self.assertFalse(target.exists());target.write_bytes((control/"naroth-perpetuity.service").read_bytes())
            sysctl("daemon-reload");sysctl("start",unit)
            a=self.healthy(1);pid=sysctl("show",unit,"-p","MainPID","--value");self.assertGreater(int(pid),1)
            self.publish(self.b);b=self.healthy(2);self.assertNotEqual(a["process"]["pid"],b["process"]["pid"])
            self.assertEqual(sysctl("show",unit,"-p","MainPID","--value"),pid)
            sysctl("restart",unit);c=self.wait(lambda r:r["phase"]=="healthy" and r["active"].startswith("slot-2-") and r["process"] and r["process"]["pid"]!=b["process"]["pid"])
            self.assertNotEqual(sysctl("show",unit,"-p","MainPID","--value"),pid)
            self.assertNotEqual(c["process"]["pid"],b["process"]["pid"])
            print("SYSTEMD_WITNESS",dict(unit=unit,supervisor=pid,old_child=a["process"]["pid"],new_child=b["process"]["pid"],restarted_child=c["process"]["pid"]))
        finally:
            subprocess.run(["systemctl","--user","stop",unit],check=False);target.unlink(missing_ok=True);subprocess.run(["systemctl","--user","daemon-reload"],check=True)
def load_tests(loader,tests,pattern):
    return unittest.TestSuite([UnitTest("test_unit")])
