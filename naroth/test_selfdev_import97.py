import argparse,json,shutil,tempfile,unittest
from pathlib import Path
import self_develop96 as d
import self_evolve97 as e
import selfdev_import97 as i
import selfdev_policy97 as p
HERE=Path(__file__).resolve().parent
ART=SOURCE=DIGEST=None

def _commit(repo,message):
    d.git(repo,"add",".")
    d.git(repo,"-c","user.name=Test","-c","user.email=test@invalid","commit","-m",message)
    return d.oid(repo)

def _fixture(root):
    root=Path(root)
    source=root/"source";source.mkdir()
    for name in ("project_logs.py","build_report.py","hardware.py"):
        (source/name).write_text((HERE/name).read_text())
    d.git(source,"init")
    base=_commit(source,"fixture base")
    artifact=root/"artifact";artifact.mkdir()
    state=artifact/"evolve97";(state/"runs").mkdir(parents=True,mode=0o700)
    d.atomic(state/"origin.json",{"commit":base})
    review=artifact/"review97";review.mkdir()
    chain=[];audit={"regression":{"status":"passed"},"public":{},"heldout":{}};cursor=base
    for index,target in enumerate(p.PROBES[:4]):
        before=(source/target.path).read_text()
        candidates=list(e.mutations(before,target))
        if not candidates:raise RuntimeError("no mutation for "+target.id)
        _,revision=candidates[0]
        (source/target.path).write_text(revision)
        commit=_commit(source,"fixture "+target.id)
        tree=d.git(source,"rev-parse",commit+"^{tree}")
        patch=d.code.git(source,"diff",cursor,commit)
        bundle=root/("candidate-%d.bundle"%index)
        d.git(source,"bundle","create",str(bundle),"HEAD","^"+cursor)
        bundle_bytes=bundle.read_bytes()
        evaluation={"regression":{"status":"passed"},"public":{target.id:{"status":"passed"}},"heldout":{target.id:{"status":"passed"}}}
        experiment=("%032x"%(index+1))
        report=dict(id=experiment,target=target.id,baseline=cursor,status="verified_candidate",backend="mutation",image="sha256:"+"0"*64,
                    candidate_commit=commit,candidate_tree=tree,patch_sha256=d.digest(patch),bundle_sha256=d.digest(bundle_bytes),
                    evaluation=evaluation)
        checkpoint=d.archive(state/"waypoints.sqlite",dict(report))
        report["waypoint_checkpoint"]=checkpoint
        run=state/"runs"/experiment;run.mkdir()
        (run/"changes.patch").write_bytes(patch)
        (run/"candidate.bundle").write_bytes(bundle_bytes)
        d.atomic(run/"report.json",report)
        chain.append(dict(target=target.id,experiment=experiment,base=cursor,commit=commit,tree=tree,
                          patch_sha256=d.digest(patch),bundle_sha256=d.digest(bundle_bytes),backend="mutation",
                          evidence_sha256=d.digest(d.canonical(evaluation).encode()),waypoint_checkpoint=checkpoint))
        audit["public"][target.id]={"status":"passed"}
        audit["heldout"][target.id]={"status":"passed"}
        cursor=commit
    tip=cursor
    integration=root/"integration.bundle"
    d.git(source,"bundle","create",str(integration),"HEAD","^"+base)
    d.atomic(state/"summary.json",{"initial_source":base,"experimental_head":tip,"all_probes_passed":True})
    packet=dict(format="seth-cumulative-review-v1",original_commit=base,experimental_commit=tip,integration_branch="review/evolution",
                tree=d.git(source,"rev-parse",tip+"^{tree}"),chain=chain,trusted_digests=e.trusted_digests(),
                sandbox_image="sha256:"+"0"*64,audit=audit,integration_bundle_sha256=d.digest(integration.read_bytes()),
                rollback_commit=base,eligibility="review_only",production_authorized=False,installed=False)
    d.atomic(review/"review.json",packet)
    raw=(review/"review.json").read_bytes()
    d.atomic(review/"review-digest.json",{"sha256":d.digest(raw)})
    (review/"integration.bundle").write_bytes(integration.read_bytes())
    d.git(source,"checkout","--detach",base)
    return artifact,source,d.digest(raw)

class ImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if ART and SOURCE and DIGEST:
            cls.art_root=Path(ART);cls.source_root=Path(SOURCE);cls.digest=DIGEST
        else:
            cls.tmp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.tmp.cleanup)
            cls.art_root,cls.source_root,cls.digest=_fixture(Path(cls.tmp.name))
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.art=self.root/"artifact";shutil.copytree(self.art_root,self.art)
    def rewrite(self,fn):
        f=self.art/"review97/review.json";a=json.loads(f.read_text());fn(a);d.atomic(f,a)
        h=d.digest(f.read_bytes());d.atomic(f.with_name("review-digest.json"),dict(sha256=h));return h
    def corrupt(self,path):
        f=self.art/path;f.write_bytes(f.read_bytes()+b"x")
    def test_digest(self):
        self.corrupt("review97/review.json")
        with self.assertRaisesRegex(ValueError,"digest mismatch"):i.packet(self.art,self.digest)
    def test_bundle(self):
        self.corrupt("review97/integration.bundle")
        with self.assertRaisesRegex(ValueError,"bundle digest"):i.packet(self.art,self.digest)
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
        a,_=i.packet(self.art,self.digest);s=self.art/"evolve97"
        self.corrupt("evolve97/runs/"+a["chain"][0]["experiment"]+"/changes.patch")
        with self.assertRaisesRegex(ValueError,"patch digest"):i.evidence(s,a)
    def test_missing(self):
        a,_=i.packet(self.art,self.digest);s=self.art/"evolve97"
        (s/"runs"/a["chain"][0]["experiment"]/"report.json").unlink()
        with self.assertRaises(ValueError):i.evidence(s,a)
    def test_dirty_and_stale(self):
        a,_=i.packet(self.art,self.digest);repo=self.root/"repo";d.make_clone(self.source_root,repo);i.exact(repo,a)
        (repo/"untracked").write_text("dirty")
        with self.assertRaisesRegex(ValueError,"dirty or stale"):i.exact(repo,a)
        (repo/"untracked").unlink()
        d.git(repo,"-c","user.name=Test","-c","user.email=test@invalid","commit","--allow-empty","-m","drift")
        with self.assertRaisesRegex(ValueError,"dirty or stale"):i.exact(repo,a)
    def test_actual_packet(self):
        a,_=i.packet(self.art,self.digest);i.evidence(self.art/"evolve97",a);self.assertEqual(len(a["chain"]),4)
if __name__=="__main__":
    q=argparse.ArgumentParser();q.add_argument("--artifact",type=Path,required=True);q.add_argument("--source",type=Path,required=True);q.add_argument("--digest",required=True)
    a=q.parse_args();ART=a.artifact;SOURCE=a.source;DIGEST=a.digest
    unittest.main(argv=["test"])
