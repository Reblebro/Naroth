"""Exact Genesis artifact replay into a descendant; review-only, no remote writes."""
import argparse,shutil,json,subprocess
from pathlib import Path
import genesis_cogs105 as g,genesis_public105 as p,genesis_holdout105 as h,genesis_search105 as s,self_develop96 as d,selfdev_import97 as forge,autogenesis_worker104 as old
BASE="79504c041b6dbd199519100ba8a9be05ef57a2d2"
TREE="993411c235df8c9e177ebb6debb0e96aa0a3825a"
FILES={"synthesis65.py","composition63.py","repair_review.py"}
def main():
    a=argparse.ArgumentParser()
    for k in ("historical","fresh","artifact","out"):a.add_argument("--"+k,type=Path,required=True)
    a.add_argument("--image",required=True);q=a.parse_args();q.out.mkdir()
    hist=q.historical.resolve();fresh=q.fresh.resolve();base=d.oid(fresh)
    g.need(d.oid(hist)==BASE and d.clean(hist) and d.clean(fresh),"exact clean lineage")
    g.need(d.git(fresh,"merge-base",BASE,base)==BASE,"descendant")
    review=json.loads((q.artifact/"review.json").read_text());r=review["modes"]["deterministic"]
    g.need(review["source"]==BASE and review["production_authorized"] is False and r["verified"]==3 and r["regression"]["tree"]==TREE,"review provenance")
    export=q.artifact/"reviewed-files"
    g.need({x.name for x in export.iterdir()}==FILES and set(r["files"])==FILES,"exact reviewed file scope")
    hashes={}
    for name in sorted(FILES):
        f=export/name;g.need(f.is_file() and not f.is_symlink() and f.read_text()==r["files"][name],"artifact file drift")
        g.need((hist/name).read_bytes()==(fresh/name).read_bytes(),"affected preimage drift")
        compile(f.read_bytes(),name,"exec",dont_inherit=True)
        hashes[name]=g.sha(f.read_bytes())
        shutil.copyfile(f,hist/name);shutil.copyfile(f,fresh/name)
    d.git(hist,"add","--",*sorted(FILES));g.need(d.git(hist,"write-tree")==TREE,"reconstructed exact verified tree")
    g.need(set(d.git(fresh,"diff","--name-only").splitlines())==FILES and not d.git(fresh,"diff","--summary"),"scope")
    d.git(fresh,"add","--",*sorted(FILES))
    d.git(fresh,"-c","user.name=Naroth review","-c","user.email=naroth@invalid","commit","-m","Replay exact independently verified Genesis repairs onto Cognition review")
    observations={}
    for key in p.CASES:
        c=p.contract(hist,BASE,key)
        # The same public inputs and frozen, exact-deduplicated held-out inputs.
        public=c["public"];seen={g.digest(x[:2]) for x in public};held=[x for x in h.rows(key) if g.digest(x[:2]) not in seen]
        a=s.observe(fresh,q.image,public);b=s.observe(fresh,q.image,held)
        g.need(a["passed"]==a["total"] and b["passed"]==b["total"],"replayed semantic gate")
        observations[key]=dict(public=[a["passed"],a["total"]],heldout=[b["passed"],b["total"]])
    full=forge.full_tests(fresh,q.image,profile="current");extra=old.extra_regression(fresh,q.image)
    g.need(d.clean(fresh),"cumulative source changed")
    report=dict(format="cognition-cumulative-review-v1",base=base,tip=d.oid(fresh),tree=d.git(fresh,"rev-parse","HEAD^{tree}"),historical_tree=TREE,files=hashes,observations=observations,regression=full["receipt"]["counts"],extra=extra,production_authorized=False)
    d.atomic(q.out/"integration.json",report);print("COGNITION_CUMULATIVE",g.canonical(report),flush=True)
if __name__=="__main__":main()
