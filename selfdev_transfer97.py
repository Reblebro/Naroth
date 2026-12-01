"""Conservative transfer of an exact verified Forge chain to a fresh descendant.
No remote writes, no deployment. Original packet approval never authorizes new source.
"""
import argparse,json,re,time
from pathlib import Path
import self_develop96 as d
import self_evolve97 as e
import selfdev_import97 as i
import selfdev_policy97 as p
import selfdev_review97 as r
REQ=r.require

def preflight(old,fresh,packet):
    i.exact(old,packet)
    REQ(d.clean(fresh),"fresh source dirty")
    base=d.oid(fresh)
    REQ(d.git(fresh,"merge-base",packet["original_commit"],base)==packet["original_commit"],"fresh source not a descendant")
    paths={p.BY_ID[x["target"]].path for x in packet["chain"]}
    for name in sorted(paths):
        REQ(d.code.git(old,"show",packet["original_commit"]+":"+name)==d.code.git(fresh,"show",base+":"+name),"affected file drift: "+name)
    for name,digest in packet["trusted_digests"].items():
        REQ(d.digest(d.code.git(fresh,"show",base+":"+name))==digest,"trusted policy drift: "+name)
    return base

def transfer(old,fresh,artifact,dest,digest,image,full_image):
    old=old.resolve();fresh=fresh.resolve();artifact=artifact.resolve();dest=dest.resolve()
    REQ(not dest.exists() and all(not dest.is_relative_to(x) and not x.is_relative_to(dest) for x in (old,fresh,artifact)),"destination scope")
    packet,_=i.packet(artifact,digest);base=preflight(old,fresh,packet)
    dest.mkdir(mode=0o700)
    # Reconstruct historical exact source and re-run its independent tests.
    i.integrate(old,artifact,dest/"historical",digest,image,full_image)
    original=dest/"historical/recreated/integration"
    work=dest/"integration";d.make_clone(fresh,work)
    state=artifact/"evolve97";rows=[];before=e.observe(work,image,time.monotonic()+300)
    for x in packet["chain"]:
        t=p.BY_ID[x["target"]];start=d.oid(work)
        patch=i.read(state/"runs"/x["experiment"]/"changes.patch",e.MAX_PATCH)
        REQ(d.digest(patch)==x["patch_sha256"],"patch drift")
        REQ(before["public"][t.id]["status"]=="failed","already repaired or changed behavior: "+t.id)
        e.apply(work,t,patch)
        actual=(work/t.path).read_bytes()
        expected=d.code.git(original,"show",x["commit"]+":"+t.path)
        REQ(actual==expected,"replayed file differs from original verified bytes")
        after=e.observe(work,image,time.monotonic()+300)
        REQ(e.compare(before,after,t.id)=="verified_candidate","fresh independent verification rejected: "+t.id)
        d.git(work,"add","--",t.path);d.git(work,"-c","user.name=Seth Review","-c","user.email=seth@invalid","commit","-m","Re-evaluated "+t.id)
        tip=d.oid(work);rows.append(dict(target=t.id,old_experiment=x["experiment"],base=start,commit=tip,patch_sha256=x["patch_sha256"],before=before,after=after))
        before=after
    REQ(all(v["status"]=="passed" for v in e.all_results(before)),"final audit failed")
    tip=d.oid(work);d.git(work,"branch","review/evolution",tip)
    result=i.full_tests(work,full_image,profile="current")
    REQ(d.oid(fresh)==base and d.clean(fresh) and d.oid(work)==tip and d.clean(work) and d.git(work,"rev-parse",i.REF)==tip,"source or branch moved")
    bundle=dest/"integration.bundle";d.git(work,"bundle","create",str(bundle),i.REF,"^"+base)
    d.git(work,"bundle","verify",str(bundle))
    changes={name:d.digest((work/name).read_bytes()) for name in sorted({p.BY_ID[x["target"]].path for x in packet["chain"]})}
    receipt=dict(format="seth-fresh-transfer-v1",historical_packet_sha256=digest,historical_tip=packet["experimental_commit"],base=base,tip=tip,tree=d.git(work,"rev-parse","HEAD^{tree}"),chain=rows,changed_file_sha256=changes,audit=before,full_regression=result,bundle_sha256=d.digest(bundle.read_bytes()),eligibility="review_only",production_authorized=False,installed=False)
    d.atomic(dest/"transfer.json",receipt)
    # Exact files for an owner-reviewed integration branch; no credentialed CI push.
    export=dest/"reviewed-files";export.mkdir()
    for name in changes:(export/name).write_bytes((work/name).read_bytes())
    print("TRANSFER97",d.canonical({k:v for k,v in receipt.items() if k not in ("chain","audit","full_regression")}|{"targets":[x["target"] for x in rows],"counts":result["receipt"]["counts"]}),flush=True)
def main():
    a=argparse.ArgumentParser()
    for k in ("old","fresh","artifact","dest"):a.add_argument("--"+k,type=Path,required=True)
    a.add_argument("--digest",required=True);a.add_argument("--full-image",required=True)
    q=a.parse_args();transfer(q.old,q.fresh,q.artifact,q.dest,q.digest,d.image_id(),q.full_image)
if __name__=="__main__":main()
