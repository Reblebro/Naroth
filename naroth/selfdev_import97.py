"""Review-only import of the original v97 evidence chain. No remote writes."""
import argparse,json,re,shutil,subprocess,tarfile,tempfile
from pathlib import Path
import self_develop96 as d
import self_evolve97 as e
import selfdev_review97 as r
import selfdev_policy97 as p
ROOT=Path(__file__).resolve().parent
REQ=r.require
REF="refs/heads/review/evolution"
MAX=8*1024*1024
def read(path,n=MAX):return r.bounded(path,n)
def doc(path):return json.loads(read(path,2*1024*1024))
def packet(artifact,expected):
    folder=artifact/"review97";raw=read(folder/"review.json")
    REQ(re.fullmatch("[0-9a-f]{64}",expected) and d.digest(raw)==expected,"review digest mismatch")
    REQ(doc(folder/"review-digest.json")=={"sha256":expected},"review receipt mismatch")
    a=json.loads(raw)
    REQ(a["format"]=="seth-cumulative-review-v1" and a["eligibility"]=="review_only" and a["production_authorized"] is False and a["installed"] is False,"unexpected authorization")
    REQ(a["trusted_digests"]==e.trusted_digests(),"trusted policy drift")
    REQ(a["integration_branch"]=="review/evolution" and a["rollback_commit"]==a["original_commit"],"branch or rollback mismatch")
    REQ(all(r.oid(a[k]) for k in ("original_commit","experimental_commit","tree")),"object identity")
    cursor=a["original_commit"];targets=set();commits={a["original_commit"]};experiments=set()
    REQ(type(a["chain"]) is list and 1<=len(a["chain"])<=32,"chain length")
    for x in a["chain"]:
        REQ(type(x) is dict,"chain record shape")
        REQ(x.get("base")==cursor and r.oid(x.get("commit")) and r.oid(x.get("tree")),"ancestry mismatch")
        REQ(x["commit"] not in commits and x["commit"]!=x["base"],"non-advancing or repeated commit")
        REQ(type(x.get("experiment")) is str and re.fullmatch("[a-f0-9]{32}",x["experiment"]),"experiment identity")
        REQ(x.get("target") in p.BY_ID and x["target"] not in targets and x["experiment"] not in experiments,"duplicate or unsupported chain")
        REQ(x.get("backend")=="mutation","unsupported backend")
        REQ(type(x.get("waypoint_checkpoint")) is int and x["waypoint_checkpoint"]>=1,"waypoint checkpoint")
        for key in ("patch_sha256","bundle_sha256","evidence_sha256"):
            REQ(type(x.get(key)) is str and re.fullmatch("[0-9a-f]{64}",x[key]),"chain digest")
        cursor=x["commit"];targets.add(x["target"]);commits.add(cursor);experiments.add(x["experiment"])
    REQ(cursor==a["experimental_commit"] and a["chain"][-1]["tree"]==a["tree"],"tip/tree mismatch")
    REQ(all(x["status"]=="passed" for x in e.all_results(a["audit"])),"missing audit")
    bundle=read(folder/"integration.bundle")
    REQ(d.digest(bundle)==a["integration_bundle_sha256"],"bundle digest mismatch")
    return a,bundle
def exact(source,a):
    REQ(d.clean(source) and d.oid(source)==a["original_commit"],"dirty or stale source")
def evidence(state,a):
    REQ(doc(state/"origin.json")["commit"]==a["original_commit"],"origin mismatch")
    summary=doc(state/"summary.json")
    REQ(summary["experimental_head"]==a["experimental_commit"] and summary["all_probes_passed"] is True,"summary mismatch")
    REQ(not any((state/n).exists() for n in ("active.json","pending-promotion.json","waypoints.sqlite-wal","waypoints.sqlite-shm")),"unfinished evidence")
    read(state/"waypoints.sqlite")
    accepted=set()
    for folder in (state/"runs").iterdir():
        REQ(folder.is_dir() and not folder.is_symlink(),"unsafe evidence folder")
        rec=doc(folder/"report.json")
        if rec.get("status")=="verified_candidate":accepted.add(folder.name)
    REQ(accepted=={x["experiment"] for x in a["chain"]},"missing or extra accepted records")
    for x in a["chain"]:
        folder=state/"runs"/x["experiment"];rec=doc(folder/"report.json")
        for k,j in (("id","experiment"),("target","target"),("baseline","base"),("candidate_commit","commit"),("candidate_tree","tree"),("patch_sha256","patch_sha256"),("bundle_sha256","bundle_sha256"),("backend","backend"),("waypoint_checkpoint","waypoint_checkpoint")):
            REQ(rec[k]==x[j],"experiment mismatch "+k)
        REQ(d.digest(d.canonical(rec["evaluation"]).encode())==x["evidence_sha256"],"evaluation digest mismatch")
        REQ(d.digest(read(folder/"changes.patch",e.MAX_PATCH))==x["patch_sha256"],"patch digest mismatch")
        REQ(d.digest(read(folder/"candidate.bundle"))==x["bundle_sha256"],"individual bundle digest mismatch")
def chain_path(repo,name):
    # Historical verification loads the original pinned controller, which
    # predates the compact layout. Keep its original flat path contract.
    return d.repo_path(repo,name) if hasattr(d,"repo_path") else name

def chain(repo,a):
    REQ(d.git(repo,"rev-list","--reverse","--ancestry-path",a["original_commit"]+".."+a["experimental_commit"]).splitlines()==[x["commit"] for x in a["chain"]],"unexpected ancestry")
    for x in a["chain"]:
        t=p.BY_ID[x["target"]]
        REQ(x["backend"]=="mutation","unsupported backend")
        REQ(d.git(repo,"rev-list","--parents","-n","1",x["commit"]).split()==[x["commit"],x["base"]],"unexpected parent")
        REQ(d.git(repo,"rev-parse",x["commit"]+"^{tree}")==x["tree"],"tree mismatch")
        REQ(d.git(repo,"diff","--name-only",x["base"],x["commit"],"--").splitlines()==[chain_path(repo,t.path)] and not d.git(repo,"diff","--summary",x["base"],x["commit"],"--"),"scope or metadata violation")
        before=d.code.git(repo,"show",x["base"]+":"+chain_path(repo,t.path)).decode()
        after=d.code.git(repo,"show",x["commit"]+":"+chain_path(repo,t.path)).decode()
        REQ(any(v==after for _,v in e.mutations(before,t)),"not a reproducible trusted mutation")
        compile(after,t.path,"exec")
def full_tests(candidate,image,profile='historical'):
    REQ(profile in ('historical','current'),'unsupported regression profile')
    REQ(re.fullmatch(r'sha256:[0-9a-f]{64}',image),'test image identity')
    with tempfile.TemporaryDirectory() as tmp:
        t=Path(tmp);view=t/"view";view.mkdir();checks=t/"checks";checks.mkdir()
        archive=t/"src.tar"
        with archive.open("wb") as f:
            subprocess.run(["git","-C",str(candidate),"archive","HEAD"],env=d.code.git_env(),stdout=f,check=True,timeout=30)
        REQ(archive.stat().st_size<=128*1024*1024,"archive size")
        with tarfile.open(archive) as f:
            members=f.getmembers()
            REQ(len(members)<=5000 and all(x.isdir() or x.isfile() for x in members) and sum(x.size for x in members)<=128*1024*1024,"archive scope")
            f.extractall(view,filter="data")
        shutil.copyfile(ROOT/"selfdev_full_regression97.py",checks/"probe.py")
        (checks/"profile.txt").write_text(profile)
        result=d.sandbox(view,checks,"regression",image,timeout=60)
        REQ(result["status"]=="passed","imported regression failed: "+result["output"][-4000:])
        counts=result["receipt"].get("counts",{})
        required={"brain":120,"development":29,"diagnostics":31}
        if profile=="current":required.update(development=30,operations=11)
        REQ(set(counts)==set(required) and all(type(counts[k]) is int and counts[k]>=n for k,n in required.items()),"incomplete tests")
        return result
def integrate(source,artifact,dest,expected,image,full_image):
    source=source.resolve();artifact=artifact.resolve();dest=dest.resolve()
    REQ(not dest.exists() and all(not dest.is_relative_to(x) and not x.is_relative_to(dest) for x in (source,artifact)),"destination scope")
    a,bundle=packet(artifact,expected);exact(source,a);REQ(a["sandbox_image"]==image,"sandbox image drift")
    old=artifact/"evolve97";evidence(old,a)
    dest.mkdir(mode=0o700);state=dest/"evidence";shutil.copytree(old,state,symlinks=True)
    REQ(not any(x.is_symlink() for x in state.rglob("*")),"symlink evidence")
    repo=state/"experimental-repo";d.make_clone(source,repo)
    b=dest/"original.bundle";b.write_bytes(bundle)
    d.git(repo,"bundle","verify",str(b));d.git(repo,"fetch","--no-tags","--",str(b),REF)
    REQ(d.git(repo,"rev-parse","FETCH_HEAD")==a["experimental_commit"],"bundle tip mismatch")
    d.git(repo,"checkout","--detach",a["experimental_commit"]);chain(repo,a)
    fresh=r.build(source,state,dest/"recreated",image)
    for k in ("original_commit","experimental_commit","tree","chain","trusted_digests","sandbox_image"):
        REQ(fresh[k]==a[k],"recreated review mismatch "+k)
    candidate=dest/"recreated/integration"
    REQ(d.git(candidate,"rev-parse",REF)==a["experimental_commit"],"branch moved")
    results=full_tests(candidate,full_image);exact(source,a)
    REQ(d.clean(candidate) and d.oid(candidate)==a["experimental_commit"] and d.git(candidate,"rev-parse",REF)==a["experimental_commit"],"branch moved")
    out=dict(format="seth-reviewed-integration-v1",original_commit=a["original_commit"],integration_commit=a["experimental_commit"],tree=a["tree"],branch=REF,packet_sha256=expected,targets=[x["target"] for x in a["chain"]],audit_passed=True,regression=results,rollback_commit=a["rollback_commit"],production_authorized=False,installed=False,eligibility="review_only")
    d.atomic(dest/"integration-receipt.json",out)
    print("IMPORT97",d.canonical({k:v for k,v in out.items() if k!="regression"}|{"counts":results["receipt"]["counts"]}),flush=True)
def main():
    q=argparse.ArgumentParser()
    for k in ("repo","artifact","dest"):q.add_argument("--"+k,type=Path,required=True)
    q.add_argument("--digest",required=True);q.add_argument("--full-image",required=True)
    a=q.parse_args();integrate(a.repo,a.artifact,a.dest,a.digest,d.image_id(),a.full_image)
if __name__=="__main__":main()
