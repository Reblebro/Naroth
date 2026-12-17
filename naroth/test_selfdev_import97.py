import argparse,hashlib,json,shutil,subprocess,tempfile,unittest
from pathlib import Path
import selfdev_import97 as i
import self_develop96 as d

def local_fixture(root):
    """Build a real small local evidence packet for discovery runs without CI args."""
    source=root/"source";source.mkdir();artifact=root/"artifact";(artifact/"review97").mkdir(parents=True);state=artifact/"evolve97";(state/"runs").mkdir(parents=True)
    def git(*args):return subprocess.check_output(["git","-C",str(source),*args],text=True).strip()
    subprocess.run(["git","init","-q",str(source)],check=True)
    git("config","user.name","Test");git("config","user.email","test@invalid")
    (source/"README.txt").write_text("fixture\n");git("add","README.txt");git("commit","-q","-m","base");base=git("rev-parse","HEAD")
    git("checkout","-q","-b","experimental");cursor=base;chain=[]
    for index,target in enumerate(sorted(i.p.BY_ID)[:4]):
        (source/"README.txt").write_text(f"fixture {index}\n");git("add","README.txt");git("commit","-q","-m",f"step {index}")
        commit=git("rev-parse","HEAD");tree=git("rev-parse","HEAD^{tree}");experiment=hashlib.sha256(f"{target}:{index}".encode()).hexdigest()[:32]
        patch=f"patch {index}\n".encode();bundle=f"bundle {index}\n".encode();evaluation={"step":index,"status":"passed"}
        folder=state/"runs"/experiment;folder.mkdir();(folder/"changes.patch").write_bytes(patch);(folder/"candidate.bundle").write_bytes(bundle)
        row=dict(id=experiment,target=target,baseline=cursor,candidate_commit=commit,candidate_tree=tree,patch_sha256=d.digest(patch),bundle_sha256=d.digest(bundle),backend="mutation",waypoint_checkpoint=index+1,evaluation=evaluation,status="verified_candidate")
        d.atomic(folder/"report.json",row)
        chain.append(dict(target=target,experiment=experiment,base=cursor,commit=commit,tree=tree,patch_sha256=row["patch_sha256"],bundle_sha256=row["bundle_sha256"],backend=row["backend"],evidence_sha256=d.digest(d.canonical(evaluation).encode()),waypoint_checkpoint=row["waypoint_checkpoint"]))
        cursor=commit
    git("checkout","-q","--detach",base)
    d.atomic(state/"origin.json",{"commit":base});d.atomic(state/"summary.json",{"experimental_head":cursor,"all_probes_passed":True});(state/"waypoints.sqlite").write_bytes(b"")
    audit={"regression":{"status":"passed"},"public":{"probe":{"status":"passed"}},"heldout":{"probe":{"status":"passed"}}}
    bundle=b"integration bundle\n";(artifact/"review97"/"integration.bundle").write_bytes(bundle)
    packet=dict(format="seth-cumulative-review-v1",original_commit=base,experimental_commit=cursor,integration_branch="review/evolution",tree=chain[-1]["tree"],chain=chain,trusted_digests=i.e.trusted_digests(),sandbox_image="sha256:"+"0"*64,audit=audit,integration_bundle_sha256=d.digest(bundle),rollback_commit=base,eligibility="review_only",production_authorized=False,installed=False,required=[],risk="Synthetic local fixture for discovery tests.")
    d.atomic(artifact/"review97"/"review.json",packet)
    digest=d.digest((artifact/"review97"/"review.json").read_bytes());d.atomic(artifact/"review97"/"review-digest.json",{"sha256":digest})
    return artifact,source,digest

class ImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global ART,SOURCE,DIGEST
        if "ART" not in globals():
            cls._fixture=tempfile.TemporaryDirectory();cls.addClassCleanup(cls._fixture.cleanup)
            ART,SOURCE,DIGEST=local_fixture(Path(cls._fixture.name))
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
    def test_chain_path_uses_flat_repo_contract(self):
        expected=d.repo_path(SOURCE,"hardware.py") if hasattr(d,"repo_path") else "hardware.py"
        self.assertEqual(i.chain_path(SOURCE,"hardware.py"),expected)
        self.assertTrue(expected.endswith("hardware.py"))
    def test_chain_replays_real_mutation_commit(self):
        repo=self.root/"chain-repo";repo.mkdir()
        shutil.copyfile(Path(__file__).resolve().parent/"project_logs.py",repo/"project_logs.py")
        d.git(repo,"init");d.git(repo,"add","project_logs.py")
        d.git(repo,"-c","user.name=Test","-c","user.email=test@invalid","commit","-m","base")
        base=d.oid(repo);target=i.p.BY_ID["python-traceback"]
        before=(repo/"project_logs.py").read_text()
        strategy,after=next(i.e.mutations(before,target))
        self.assertNotEqual(after,before)
        self.assertIsInstance(strategy,str)
        (repo/"project_logs.py").write_text(after)
        d.git(repo,"add","project_logs.py")
        d.git(repo,"-c","user.name=Test","-c","user.email=test@invalid","commit","-m","mutation")
        commit=d.oid(repo);tree=d.git(repo,"rev-parse","HEAD^{tree}")
        packet=dict(original_commit=base,experimental_commit=commit,
                    chain=[dict(target=target.id,base=base,commit=commit,tree=tree,backend="mutation")])
        i.chain(repo,packet)
        self.assertEqual(d.oid(repo),commit)
if __name__=="__main__":
    q=argparse.ArgumentParser();q.add_argument("--artifact",type=Path,required=True);q.add_argument("--source",type=Path,required=True);q.add_argument("--digest",required=True)
    a=q.parse_args();ART=a.artifact;SOURCE=a.source;DIGEST=a.digest
    unittest.main(argv=["test"])
