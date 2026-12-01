"""Disposable actual updater pointer/health fixtures. No live host or GitHub writes."""
import importlib.util,json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch

spec=importlib.util.spec_from_file_location("managed",Path(__file__).with_name("managed_updates.py"))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class RuntimeHealthTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name);self.root=self.home/"activation";self.root.mkdir()
        self.app=self.home/"app";self.app.mkdir()
        self.model=self.home/".local/state/seth-room/model-cache/current.pt"
        self.model.parent.mkdir(parents=True);self.model.write_bytes(b"fixture-model")
        (self.app/".system-python").write_text(sys.executable)
        self.data=self.home/"waypoints.sqlite";self.data.write_bytes(b"owner-data")
        self.settings=self.home/"settings.json";self.settings.write_bytes(b'{"owner":true}')
        for k,v in (("HOME",self.home),("ROOT",self.root),("APP",self.app)):
            c=patch.object(m,k,v);c.start();self.addCleanup(c.stop)
        self.repo=self.home/"repo";self.repo.mkdir()
        self.git("init")
        self.releases={};self.current_release=None
        self.old=self.release(92,"old")
        self.good=self.release(93,"good")
        self.bad=self.release(94,"bad",bad=True)
        initial=self.root/f"runtime-92-{self.old['commit']}-1";initial.mkdir()
        for entry in self.old["entries"]:(initial/entry["path"]).write_bytes(self.old["blobs"][entry["sha"]])
        m.pointer("current",initial);self.initial=initial
        self.current_release=self.good
        c=patch.object(m,"gh",side_effect=self.transport);c.start();self.addCleanup(c.stop)
    def git(self,*args):
        return subprocess.check_output(["git","-C",str(self.repo),*args],stderr=subprocess.DEVNULL).decode().strip()
    def release(self,seq,version,bad=False):
        # This fixture really executes as a subprocess, but is not a trained AI.
        code=f"""import json,sys,os
if {bad!r} and os.path.basename(os.path.dirname(sys.argv[0]))=="current":raise SystemExit(7)
if sys.argv[1]=="info":print(json.dumps({{"parameters":1,"fixture_version":{version!r}}}))
elif sys.argv[1]=="complete":print({version!r})
else:raise SystemExit(4)
"""
        (self.repo/"native.py").write_text(code)
        for n in ("runtime_profile.py","fast_decode.py","settings.py","hardware.py"):
            (self.repo/n).write_text("# fixture\n")
        self.git("add",".");self.git("-c","user.name=Test","-c","user.email=test@invalid","commit","-m",version)
        commit=self.git("rev-parse","HEAD");tree=self.git("rev-parse","HEAD^{tree}");entries=[];blobs={}
        for f in sorted(self.repo.glob("*.py")):
            raw=f.read_bytes();oid=m.sha(raw);blobs[oid]=raw
            entries.append(dict(path=f.name,type="blob",mode="100644",sha=oid,size=len(raw)))
        data=dict(commit=commit,tree=tree,entries=entries,blobs=blobs,sequence=seq,version="v0."+str(seq)+"-source")
        self.releases[commit]=data;return data
    def transport(self,endpoint,limit=m.LIMIT,raw=False):
        a=self.current_release
        if endpoint.startswith("contents/"):return json.dumps(dict(format="seth-runtime-activation-v1",sequence=a["sequence"],commit=a["commit"],version=a["version"])).encode()
        if endpoint.startswith("git/commits/"):
            x=self.releases[endpoint.split("/")[-1]];return json.dumps(dict(sha=x["commit"],tree={"sha":x["tree"]})).encode()
        if endpoint.startswith("git/trees/"):
            x=next(x for x in self.releases.values() if x["tree"]==endpoint.split("/")[-1]);return json.dumps(dict(tree=x["entries"],truncated=False)).encode()
        if endpoint.startswith("git/blobs/"):
            oid=endpoint.split("/")[-1];return next(x["blobs"][oid] for x in self.releases.values() if oid in x["blobs"])
        raise ValueError("unexpected API endpoint")
    def running(self):
        return subprocess.check_output([sys.executable,str(self.root/"current/native.py"),"complete"],text=True).strip()
    def health(self):return json.loads((self.root/"runtime-health.json").read_text())
    def data_preserved(self):
        self.assertEqual(self.data.read_bytes(),b"owner-data")
        self.assertEqual(self.settings.read_bytes(),b'{"owner":true}')
        self.assertEqual(self.model.read_bytes(),b"fixture-model")
    def test_success_and_failed_health_rollback(self):
        self.assertIn("activated",m.runtime());self.assertEqual(self.running(),"good")
        self.assertEqual(self.health()["installed_commit"],self.good["commit"])
        self.assertTrue(self.health()["health_verified"]);self.assertEqual(m.named_pointer("previous"),self.initial)
        current=m.named_pointer("current");self.current_release=self.bad
        self.assertIn("rolled back unhealthy",m.runtime());self.assertEqual(self.running(),"good")
        self.assertEqual(m.named_pointer("current"),current);self.assertEqual(m.named_pointer("previous"),self.initial)
        receipt=self.health();self.assertEqual(receipt["candidate_commit"],self.bad["commit"]);self.assertEqual(receipt["installed_commit"],self.good["commit"])
        self.assertTrue(receipt["health_verified"]);self.assertEqual(receipt["status"],"rolled_back")
        self.assertFalse((self.root/"runtime-pending.json").exists());self.assertIn("quarantined",m.runtime());self.data_preserved()
    def test_interruption_recovers_without_network(self):
        self.assertIn("activated",m.runtime())
        current=m.named_pointer("current")
        journal=dict(format="seth-runtime-pending-v1",old=self.initial.name,previous=None,candidate=current.name,sequence=93,commit=self.good["commit"])
        m.record(self.root/"runtime-pending.json",journal)
        with patch.object(m,"gh",side_effect=OSError("offline")):
            self.assertIn("rolled back",m.runtime())
        self.assertEqual(self.running(),"old");self.assertTrue(self.health()["health_verified"]);self.data_preserved()
    def test_tampered_blob_stays_old(self):
        original=self.transport
        def corrupted(endpoint,**kw):
            if endpoint=="git/blobs/"+next(x["sha"] for x in self.good["entries"] if x["path"]=="native.py"):return b"tampered"
            return original(endpoint,**kw)
        with patch.object(m,"gh",side_effect=corrupted),self.assertRaises((ValueError,json.JSONDecodeError)):
            m.runtime()
        self.assertEqual(self.running(),"old");self.assertFalse((self.root/"runtime-pending.json").exists());self.data_preserved()
    def test_downgrade_and_same_sequence(self):
        m.runtime();self.current_release=self.old
        with self.assertRaisesRegex(ValueError,"downgrade"):m.runtime()
        self.current_release=self.good;self.assertEqual(m.runtime(),"current")
        self.assertEqual(self.running(),"good")
    def test_corrupt_journal_fails_closed(self):
        (self.root/"runtime-pending.json").write_text('{"format":"bad"}')
        with self.assertRaises(ValueError):m.runtime()
        self.assertEqual(self.running(),"old")
    def test_moved_pointer_not_overwritten(self):
        m.runtime();good=m.named_pointer("current")
        bad=self.root/f"runtime-94-{self.bad['commit']}-1";bad.mkdir()
        m.record(self.root/"runtime-pending.json",dict(format="seth-runtime-pending-v1",old=self.initial.name,previous=None,candidate=good.name,sequence=93,commit=self.good["commit"]))
        m.pointer("current",bad)
        with self.assertRaisesRegex(ValueError,"changed during activation"):m.recover_runtime()
        self.assertEqual(m.named_pointer("current"),bad)
if __name__=="__main__":unittest.main()
