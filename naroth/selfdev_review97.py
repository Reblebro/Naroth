"""Reconstitute a cumulative experimental chain for review, not activation.
Run with the trusted controller on an unchanged source checkout. No remote writes.
Receipts and bundles are local evidence, not signatures or deployment authorization.
"""
import argparse,fcntl,json,re,subprocess,time
from pathlib import Path
import self_develop96 as d
import self_evolve97 as e
import selfdev_policy97 as p

def require(value,msg):
    if not value:raise ValueError(msg)

def oid(value):return isinstance(value,str) and re.fullmatch(r"[a-f0-9]{40}",value) is not None

def bounded(path,n):
    require(path.is_file() and not path.is_symlink(),"artifact missing or symlink")
    with path.open("rb") as f:raw=f.read(n+1)
    require(len(raw)<=n,"artifact too large");return raw

def build(source,state,dest,image):
    source,state=d.safe_state(source,state);dest=dest.resolve()
    require(not dest.exists() and not dest.is_relative_to(source) and not dest.is_relative_to(state) and not source.is_relative_to(dest) and not state.is_relative_to(dest),"review destination must be new and separate")
    with (state/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        require(not (state/"active.json").exists() and not (state/"pending-promotion.json").exists(),"unfinished experiment")
        origin=d.load(state/"origin.json");summary=d.load(state/"summary.json")
        base=origin["commit"];tip=summary["experimental_head"]
        require(oid(base) and oid(tip) and d.oid(source)==base and d.clean(source),"source drift or dirty checkout; re-evaluation required")
        require(summary["initial_source"]==base and summary["all_probes_passed"] is True,"cumulative audit missing")
        require(d.oid(state/"experimental-repo")==tip,"experimental head changed")
        trusted=e.trusted_digests();records={}
        archived={r.get("id"):r for r in e.history(state/"waypoints.sqlite")}
        for folder in (state/"runs").iterdir():
            if not folder.is_dir() or folder.is_symlink():continue
            f=folder/"report.json"
            if not f.is_file():continue
            row=json.loads(bounded(f,2*1024*1024))
            require(type(row) is dict,"experiment report shape")
            if row.get("status")!="verified_candidate":continue
            require(type(row.get("id")) is str and row["id"]==folder.name and re.fullmatch(r"[a-f0-9]{32}",folder.name),"experiment identity")
            record=archived.get(row["id"])
            require(type(record) is dict and record=={k:v for k,v in row.items() if k!="waypoint_checkpoint"},"Waypoint evidence mismatch")
            require(row.get("trusted_digests")==trusted and row.get("image")==image,"verification policy or sandbox image drift")
            require(oid(row["baseline"]) and oid(row["candidate_commit"]) and oid(row["candidate_tree"]),"commit identity")
            require(row["baseline"] not in records,"ambiguous chain")
            require(e.compare(row["observation"],row["evaluation"],row["target"])=="verified_candidate","unverified result")
            records[row["baseline"]]=(folder,row)
        require(0<len(records)<=32,"missing or excessive candidate history")
        dest.mkdir(mode=0o700);repo=dest/"integration";d.make_clone(source,repo)
        cursor=base;chain=[];targets=set()
        while cursor!=tip:
            require(cursor in records and len(chain)<32,"broken candidate chain")
            folder,row=records.pop(cursor);target=p.BY_ID[row["target"]]
            require(target.id not in targets,"duplicate target in chain");targets.add(target.id)
            patch=bounded(folder/"changes.patch",e.MAX_PATCH)
            bundle=bounded(folder/"candidate.bundle",4*1024*1024)
            require(d.digest(patch)==row["patch_sha256"] and d.digest(bundle)==row["bundle_sha256"],"artifact digest mismatch")
            # Apply the recorded patch to the exact prior tree, then independently
            # compare its Git tree against the bundle's original candidate.
            e.apply(repo,target,patch)
            d.git(repo,"add","--",d.repo_path(repo,target.path));computed=d.git(repo,"write-tree")
            require(computed==row["candidate_tree"],"patch does not reproduce reviewed tree")
            d.git(repo,"reset","--hard",cursor)
            copy=dest/"incoming.bundle";copy.write_bytes(bundle)
            d.git(repo,"bundle","verify",str(copy));d.git(repo,"fetch","--no-tags","--",str(copy),"HEAD")
            new=row["candidate_commit"]
            require(d.git(repo,"rev-parse","FETCH_HEAD")==new and d.git(repo,"rev-parse",new+"^")==cursor and d.git(repo,"rev-parse",new+"^{tree}")==computed,"bundle ancestry/tree mismatch")
            d.git(repo,"checkout","--detach",new);copy.unlink()
            chain.append(dict(target=target.id,experiment=row["id"],base=cursor,commit=new,tree=computed,
                patch_sha256=row["patch_sha256"],bundle_sha256=row["bundle_sha256"],backend=row["backend"],
                evidence_sha256=d.digest(d.canonical(row["evaluation"]).encode()),waypoint_checkpoint=row["waypoint_checkpoint"]))
            cursor=new
        require(not records,"unused verified candidate history")
        d.git(repo,"branch","review/evolution",tip)
        audit=e.observe(repo,image,time.monotonic()+300)
        require(all(x["status"]=="passed" for x in e.all_results(audit)),"recreated candidate failed independent audit")
        require(d.oid(source)==base and d.clean(source),"original source changed")
        final=dest/"integration.bundle";d.git(repo,"bundle","create",str(final),"refs/heads/review/evolution","^"+base)
        d.git(repo,"bundle","verify",str(final))
        packet=dict(format="seth-cumulative-review-v1",original_commit=base,experimental_commit=tip,
            integration_branch="review/evolution",tree=d.git(repo,"rev-parse","HEAD^{tree}"),chain=chain,
            trusted_digests=trusted,sandbox_image=image,audit=audit,integration_bundle_sha256=d.digest(final.read_bytes()),
            rollback_commit=base,eligibility="review_only",production_authorized=False,installed=False,
            required=["independent full CI on integration source","security review","authenticated release authorization","staging and health check","activation and rollback"],
            risk="Finite behavior tests; candidate can still fabricate observations; no security attestation.")
        d.atomic(dest/"review.json",packet)
        d.atomic(dest/"review-digest.json",dict(sha256=d.digest((dest/"review.json").read_bytes())))
        print("REVIEW97",d.canonical(dict(original=base,tip=tip,tree=packet["tree"],targets=[x["target"] for x in chain],audit_passed=True,installed=False,review_sha256=d.digest((dest/"review.json").read_bytes()))),flush=True)
        return packet

def main():
    a=argparse.ArgumentParser(description=__doc__)
    for k in ("repo","state","dest"):a.add_argument("--"+k,type=Path,required=True)
    r=a.parse_args();build(r.repo,r.state,r.dest,d.image_id())
if __name__=="__main__":main()
