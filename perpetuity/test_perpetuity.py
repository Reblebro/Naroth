import base64,fcntl,hashlib,json,os,platform,shutil,signal,subprocess,sys,tempfile,time,unittest,zipfile,io
from pathlib import Path
import verify as v,bootstrap as b,build as producer,install_review as installer
HERE=Path(__file__).resolve().parent
class Integration(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.home=Path(self.tmp.name)/"owner space café";self.home.mkdir()
        self.channel=self.home/"channel";self.channel.mkdir();self.key=self.home/"private.pem";self.pub=self.home/"public.pem"
        subprocess.run(["openssl","genpkey","-algorithm","ED25519","-out",str(self.key)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        subprocess.run(["openssl","pkey","-in",str(self.key),"-pubout","-out",str(self.pub)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.root=self.home/".local/share/naroth-perpetuity";self.state=self.home/".local/state/naroth-perpetuity"
        self.proc=None;self.addCleanup(self.shutdown)
        self.legacy=self.home/".local/share/seth-native";self.legacy.mkdir(parents=True);(self.legacy/"owner.txt").write_text("preserve me")
        d=self.home/".local/share/seth-updater";d.mkdir();(d/"release_updater.py").write_text("# legacy")
        u=self.home/".config/systemd/user";u.mkdir(parents=True);(u/"seth-updater.service").write_text("# legacy")
        self.a=self.release(1);self.b=self.release(2);self.c=self.release(3)
    def sign(self,raw,key=None):
        f=self.home/"sign-input";f.write_bytes(raw);s=self.home/"sign-output"
        subprocess.run(["openssl","pkeyutl","-sign","-rawin","-inkey",str(key or self.key),"-in",str(f),"-out",str(s)],check=True,stderr=subprocess.DEVNULL)
        return s.read_bytes()
    def release(self,seq,bad=False,hang=False):
        rt=(HERE/"runtime.py").read_bytes()+f"\n# runtime {seq}\n".encode()
        if bad or hang:
            rt=rt.replace(b"    a.state.mkdir(exist_ok=True)",b"    import time\n    time.sleep(60)" if hang else b"    raise SystemExit(9)")
        en=(HERE/"engine.py").read_bytes()+f"\n# engine {seq}\n".encode()
        raw,bundle=producer.build({"runtime.py":rt,"engine.py":en},seq,hashlib.sha1(rt).hexdigest(),hashlib.sha1(en).hexdigest(),int(time.time()))
        return raw,self.sign(raw),bundle
    def publish(self,release,corrupt=False):
        raw,sig,bundle=release;m=v.parse(raw);name=m["bundle"]["sha256"]+".zip"
        v.atomic(self.channel/name,bundle+b"bad" if corrupt else bundle);v.atomic(self.channel/"approved.sig",sig);v.atomic(self.channel/"approved.json",raw)
    def install(self):
        self.publish(self.a);r=installer.install(self.home,*self.a,self.pub,str(self.channel),1)
        self.assertTrue(r["layout"]["download_only"]);self.assertFalse(r["unit_enabled"])
        self.assertEqual(installer.install(self.home,*self.a,self.pub,str(self.channel),1)["initial"],r["initial"])
        self.assertEqual((self.legacy/"owner.txt").read_text(),"preserve me")
        (self.state/"conversations.json").write_text('{"messages":["owner"]}')
        return r
    def start(self):
        control=self.root/"control";self.proc=subprocess.Popen([sys.executable,"-B",str(control/"bootstrap.py"),"--root",str(self.root),"--state",str(self.state),"--key",str(control/"owner.pub"),"--channel",str(self.channel),"--interval","1"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    def shutdown(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:self.proc.wait(timeout=8)
            except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait(timeout=5)
        self.proc=None
    def wait(self,fn,timeout=15):
        end=time.monotonic()+timeout;last=None
        while time.monotonic()<end:
            if self.proc and self.proc.poll() is not None:raise AssertionError("supervisor exited "+str(self.proc.returncode))
            try:
                last=v.get(self.root/"status.json")
                if last and fn(last):return last
            except (OSError,ValueError):pass
            time.sleep(.03)
        raise AssertionError("status timeout "+str(last))
    def healthy(self,seq):return self.wait(lambda r:r["phase"]=="healthy" and r["active"].startswith("slot-"+str(seq)+"-") and r["process"] and r["process"]["ready"])
    def test_automatic_two_updates_and_engine_replacement(self):
        self.install();self.start();a=self.healthy(1);supervisor=self.proc.pid
        self.publish(self.b);b0=self.healthy(2)
        self.assertEqual(b0["previous"],a["active"]);self.assertNotEqual(a["process"]["pid"],b0["process"]["pid"])
        self.publish(self.c);c=self.healthy(3)
        self.assertEqual(self.proc.pid,supervisor);self.assertEqual(c["previous"],b0["active"]);self.assertNotEqual(b0["process"]["pid"],c["process"]["pid"])
        self.assertEqual(c["delivery_engine"]["slot"],b0["active"])
        self.assertEqual(c["delivery_engine"]["sha256"],v.parse(self.b[0])["files"]["engine.py"]["sha256"])
        self.assertEqual((self.state/"conversations.json").read_text(),'{"messages":["owner"]}')
        print("PERPETUITY_CHAIN",v.canon(dict(A=a,B=b0,C=c,supervisor_pid=supervisor,transport="controlled signed file channel",state_preserved=True)).decode(),flush=True)
    def test_corrupt_and_bad_health_rollback(self):
        self.install();self.start();a=self.healthy(1)
        self.publish(self.b,True);self.wait(lambda r:r["phase"]=="rejected");self.assertEqual(v.pointer(self.root,"current"),a["active"])
        self.publish(self.b);b0=self.healthy(2)
        bad=self.release(3,bad=True);self.publish(bad)
        r=self.wait(lambda r:r["phase"]=="rolled_back");self.assertEqual(r["active"],b0["active"]);self.assertTrue(r["health_verified"])
        self.wait(lambda r:r["phase"]=="quarantined");self.assertEqual(v.pointer(self.root,"current"),b0["active"])
    def test_busy_and_pause(self):
        self.install();self.start();a=self.healthy(1)
        with (self.state/"work.lock").open("a") as f:
            fcntl.flock(f,fcntl.LOCK_SH);self.publish(self.b)
            self.wait(lambda r:r["phase"]=="deferred");self.assertEqual(v.pointer(self.root,"current"),a["active"])
        self.healthy(2);(self.root/"pause").touch();self.publish(self.c);self.wait(lambda r:r["phase"]=="paused")
        self.assertTrue(v.pointer(self.root,"current").startswith("slot-2-"));(self.root/"pause").unlink();self.healthy(3)
    def test_actual_interruption_recovers_offline(self):
        self.install();self.start();a=self.healthy(1)
        self.publish(self.release(2,hang=True))
        deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            if v.pointer(self.root,"current").startswith("slot-2-"):break
            time.sleep(.01)
        else:self.fail("pointer not switched")
        self.proc.kill();self.proc.wait(timeout=5);self.proc=None
        self.assertTrue((self.root/"pending.json").exists());(self.channel/"approved.json").unlink()
        self.start();r=self.wait(lambda r:r["phase"]=="rolled_back")
        self.assertEqual(r["active"],a["active"]);self.assertTrue(r["health_verified"]);self.assertFalse((self.root/"pending.json").exists())
    def test_unauthorized_and_replay(self):
        self.install();self.start();a=self.healthy(1)
        raw,sig,bundle=self.b;self.publish((raw,b"0"*64,bundle));self.wait(lambda r:r["phase"]=="unavailable")
        self.assertEqual(v.pointer(self.root,"current"),a["active"])
        self.publish(self.b);self.healthy(2);self.publish(self.a);self.wait(lambda r:r["phase"]=="rejected" and r["reason"]=="replay_or_conflict")
    def test_manifest_and_zip_contract(self):
        raw,sig,bundle=self.a;v.verify(raw,sig,self.pub)
        for k,value in (("repository","Other/Repo"),("architecture","wrong"),("expires",0),("model","replace")):
            m=v.parse(raw);m[k]=value;r=v.canon(m)
            with self.assertRaises(ValueError):v.verify(r,self.sign(r),self.pub)
        with self.assertRaises(ValueError):v.verify(raw,b"0"*64,self.pub)
        m=v.parse(raw);f=io.BytesIO()
        with zipfile.ZipFile(f,"w") as z:z.writestr("../runtime.py",b"x");z.writestr("engine.py",b"x")
        malicious=f.getvalue();m["bundle"].update(sha256=v.sha(malicious),size=len(malicious));r=v.canon(m)
        self.root.mkdir(parents=True);(self.root/"slots").mkdir()
        with self.assertRaises(ValueError):v.stage(self.root,r,self.sign(r),malicious,self.pub)
    def test_legacy_migration_no_overwrite(self):
        r=self.install();self.assertTrue(r["layout"]["legacy_state"]);self.assertEqual((self.home/".config/systemd/user/seth-updater.service").read_text(),"# legacy")
        other=self.home/"other.pub";other.write_text("wrong key")
        with self.assertRaises(ValueError):installer.install(self.home,*self.a,other,str(self.channel),1)
if __name__=="__main__":unittest.main(verbosity=2)
