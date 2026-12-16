"""Build a real local review packet fixture in a temp dir for CLI tests.

The fixture uses real policy mutations, real Git commits, real bundles and
real review/evidence files. It is review-only and never activates anything.
"""
import atexit,difflib,hashlib,json,secrets,shutil,sqlite3,tempfile,time
from pathlib import Path
import self_develop96 as d
import self_evolve97 as e
import selfdev_policy97 as policy

ROOT=Path(__file__).resolve().parent
FORMAT="seth-cli-review-fixture-v1"
SUPPORTED_OPTIONS=("--artifact","--source","--digest")
GLOBAL_NAMES=("ART","SOURCE","DIGEST")
TARGET_IDS=("python-traceback","compiler-source-file","panic-punctuation","python-builtins-errors")
_CACHE=None
_CLEANUP=[]

def _cleanup():
    while _CLEANUP:
        path=_CLEANUP.pop()
        shutil.rmtree(path,ignore_errors=True)

atexit.register(_cleanup)

def _git(repo,*args):
    return d.git(repo,*args)

def _copy_policy_view(dest):
    for name in sorted(policy.VIEW):
        source=ROOT/name
        if not source.is_file() or source.is_symlink():
            raise ValueError("policy view file missing: "+name)
        target=dest/name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source,target)

def _make_chain(repo,base,artifact):
    prev=base
    chain=[]
    evolve=artifact/"evolve97"
    runs=evolve/"runs"
    runs.mkdir(parents=True,exist_ok=True)
    for index,target_id in enumerate(TARGET_IDS,1):
        target=policy.BY_ID[target_id]
        path=repo/target.path
        before=path.read_text(encoding="utf-8")
        mutations=list(e.mutations(before,target))
        if not mutations:
            raise ValueError("no real mutation for fixture target "+target_id)
        strategy,after=mutations[0]
        path.write_text(after,encoding="utf-8")
        compile(after,target.path,"exec",dont_inherit=True)
        _git(repo,"add","--",target.path)
        _git(repo,"-c","user.name=Fixture","-c","user.email=fixture@invalid",
             "commit","-m","Verified fixture experiment "+str(index)+" "+target_id)
        commit=_git(repo,"rev-parse","HEAD")
        tree=_git(repo,"rev-parse","HEAD^{tree}")
        patch="".join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),
                                           fromfile="a/"+target.path,tofile="b/"+target.path)).encode("utf-8")
        bundle_file=repo.parent/("fixture-%d.bundle"%index)
        _git(repo,"bundle","create",str(bundle_file),"HEAD","^"+prev)
        _git(repo,"bundle","verify",str(bundle_file))
        bundle=bundle_file.read_bytes()
        experiment=hashlib.sha256((base+"|"+target_id+"|"+str(index)).encode()).hexdigest()[:32]
        folder=runs/experiment
        folder.mkdir(parents=True)
        evaluation=dict(status="passed",fixture="real-local-mutation",target=target_id,
                        strategy=strategy,mutation_index=0)
        report=dict(id=experiment,target=target_id,baseline=prev,candidate_commit=commit,
                    candidate_tree=tree,patch_sha256=d.digest(patch),bundle_sha256=d.digest(bundle),
                    backend="mutation",waypoint_checkpoint=index,status="verified_candidate",
                    evaluation=evaluation)
        d.atomic(folder/"report.json",report)
        (folder/"changes.patch").write_bytes(patch)
        (folder/"candidate.bundle").write_bytes(bundle)
        chain.append(dict(target=target_id,experiment=experiment,base=prev,commit=commit,
                          tree=tree,patch_sha256=d.digest(patch),bundle_sha256=d.digest(bundle),
                          backend="mutation",evidence_sha256=d.digest(d.canonical(evaluation).encode()),
                          waypoint_checkpoint=index))
        prev=commit
    return chain,prev

def build_fixture():
    """Return ART, SOURCE and DIGEST for a real local review artifact fixture."""
    global _CACHE
    if _CACHE is not None:
        return dict(_CACHE)
    base_dir=Path(tempfile.mkdtemp(prefix="naroth-cli-fixture-"))
    _CLEANUP.append(base_dir)
    try:
        source=base_dir/"source"
        source.mkdir()
        _copy_policy_view(source)
        _git(source,"init","-q")
        _git(source,"checkout","-q","-b","main")
        _git(source,"add","--",".")
        _git(source,"-c","user.name=Fixture","-c","user.email=fixture@invalid",
             "commit","-m","Fixture source baseline")
        original=_git(source,"rev-parse","HEAD")
        audit=e.observe(source,"local",deadline=time.monotonic()+90,local_runner=True)
        if not all(row.get("status")=="passed" for row in e.all_results(audit)):
            raise ValueError("fixture source audit did not pass")
        _git(source,"checkout","-q","-b","review/evolution")
        artifact=base_dir/"artifact"
        artifact.mkdir()
        chain,experimental=_make_chain(source,original,artifact)
        _git(source,"checkout","-q","main")
        if d.oid(source)!=original or not d.clean(source):
            raise ValueError("fixture source is not clean at original commit")
        evolve=artifact/"evolve97"
        d.atomic(evolve/"origin.json",dict(source=str(source),commit=original,policy="fixture"))
        d.atomic(evolve/"summary.json",dict(initial_source=original,experimental_head=experimental,
                                          all_probes_passed=True))
        dbp=evolve/"waypoints.sqlite"
        conn=sqlite3.connect(str(dbp))
        try:
            conn.execute("CREATE TABLE fixture_checkpoints(id INTEGER PRIMARY KEY,note TEXT)")
            conn.executemany("INSERT INTO fixture_checkpoints VALUES(?,?)",
                             [(i,"fixture checkpoint "+str(i)) for i in range(1,len(chain)+1)])
            conn.commit()
        finally:
            conn.close()
        for extra in ("active.json","pending-promotion.json","waypoints.sqlite-wal","waypoints.sqlite-shm"):
            (evolve/extra).unlink(missing_ok=True)
        bundle_file=artifact/"integration.bundle"
        _git(source,"bundle","create",str(bundle_file),"refs/heads/review/evolution","^"+original)
        _git(source,"bundle","verify",str(bundle_file))
        review=artifact/"review97"
        review.mkdir()
        shutil.copyfile(bundle_file,review/"integration.bundle")
        bundle_digest=d.digest((review/"integration.bundle").read_bytes())
        packet=dict(format="seth-cumulative-review-v1",original_commit=original,
                    experimental_commit=experimental,integration_branch="review/evolution",
                    tree=chain[-1]["tree"],chain=chain,trusted_digests=e.trusted_digests(),
                    sandbox_image="local-fixture-audit",audit=audit,
                    integration_bundle_sha256=bundle_digest,rollback_commit=original,
                    eligibility="review_only",production_authorized=False,installed=False,
                    required=["independent full CI on integration source","security review",
                              "authenticated release authorization","staging and health check",
                              "activation and rollback"],
                    risk="Local fixture packet for CLI integrity tests; not a release candidate.")
        d.atomic(review/"review.json",packet)
        digest=d.digest((review/"review.json").read_bytes())
        d.atomic(review/"review-digest.json",dict(sha256=digest))
        _CACHE=dict(ART=str(artifact),SOURCE=str(source),DIGEST=digest)
        return dict(_CACHE)
    except BaseException:
        shutil.rmtree(base_dir,ignore_errors=True)
        raise
