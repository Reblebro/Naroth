import argparse,json,shutil,tempfile,unittest
from pathlib import Path
import selfdev_import97 as i
import self_develop96 as d
class ImportTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.art=self.root/"artifact";shutil.copytree(ART,self.art)
    def rewrite(self,fn):
        f=self.art/"review97/review.json";a=json.loads(f.read_text());fn(a);d.atomic(f,a)
        h=d.digest(f.read_bytes());d.atomic(f.with_name("review-digest.json"),dict(sha256=h));return h
    def corrupt(self,path):
        f=self.art/path;f.write_bytes(f.read_bytes()+b"x")
    def test_digest(self):
        self.corrupt("review97/review.json")
        with self.assertRaisesRegex(ValueError,"digest mismatch"):i.packet(self.art,DIGEST)
    def test_bundle(self):
        self.corrupt("review97/integration.bundle")
        with self.assertRaisesRegex(ValueError,"bundle digest"):i.packet(self.art,DIGEST)
    def test_policy(self):
        h=self.rewrite(lambda a:a["trusted_digests"].update({"self_evolve97.py":"0"*64}))
        with self.assertRaisesRegex(ValueError,"policy drift"):i.packet(self.art,h)
    def test_duplicate(self):
        h=self.rewrite(lambda a:a["chain"][1].update(target=a["chain"][0]["target"]))
        with self.assertRaisesRegex(ValueError,"duplicate"):i.packet(self.art,h)
    def test_tree(self):
        h=self.rewrite(lambda a:a.update(tree="0"*40))
        with self.assertRaisesRegex(ValueError,"tree mismatch"):i.packet(self.art,h)
    def test_patch(self):
        a,_=i.packet(self.art,DIGEST);s=self.art/"evolve97"
        self.corrupt("evolve97/runs/"+a["chain"][0]["experiment"]+"/changes.patch")
        with self.assertRaisesRegex(ValueError,"patch digest"):i.evidence(s,a)
    def test_missing(self):
        a,_=i.packet(self.art,DIGEST);s=self.art/"evolve97"
        (s/"runs"/a["chain"][0]["experiment"]/"report.json").unlink()
        with self.assertRaises(ValueError):i.evidence(s,a)
    def test_dirty_and_stale(self):
        a,_=i.packet(self.art,DIGEST);repo=self.root/"repo";d.make_clone(SOURCE,repo);i.exact(repo,a)
        (repo/"untracked").write_text("dirty")
        with self.assertRaisesRegex(ValueError,"dirty or stale"):i.exact(repo,a)
        (repo/"untracked").unlink()
        d.git(repo,"-c","user.name=Test","-c","user.email=test@invalid","commit","--allow-empty","-m","drift")
        with self.assertRaisesRegex(ValueError,"dirty or stale"):i.exact(repo,a)
    def test_actual_packet(self):
        a,_=i.packet(self.art,DIGEST);i.evidence(self.art/"evolve97",a);self.assertEqual(len(a["chain"]),4)
if __name__=="__main__":
    q=argparse.ArgumentParser();q.add_argument("--artifact",type=Path,required=True);q.add_argument("--source",type=Path,required=True);q.add_argument("--digest",required=True)
    a=q.parse_args();ART=a.artifact;SOURCE=a.source;DIGEST=a.digest
    unittest.main(argv=["test"])
