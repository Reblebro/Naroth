"""Independent replay of the already frozen actual dual-profile supervisor proposal.
Review fixture only: never create a replacement candidate or sign a release.
"""
import argparse,json,shutil,sys,tempfile
from pathlib import Path
import continuance_replay110 as r
from continuance_package110 import verify_package,package_source
from continuance_judge109 import git,blob,sha,require
from perpetuity import verify as v

PARENT="66ce8fe3658b68a3eb62f380fe92edb2b012d68f"
PTREE="b09cfb258ac0765d8501ce5e52451b04456c14cd"
CAND="e0eb6b8674dc4c32ba688034a43d99e783d7ecca"
TREE="8fd33843157a64b9618c8216e6230c89b48c64a9"
PLAN="2b03d25b139b5a0115d6ed54b49609243116869cb043791083133b495782b28f"
PINS={
 "freeze.json":"a7c150c8bb462b076f8990e019ffef8b6cd1ce04f6c64a31a7c1a3a5c1fbc3ae",
 "identity.json":"5fe91e7271fe8515fe2c1b85836b488c8bd4a871444869e41b6f3f7c86ca98d8",
 "package.json":"f0007ab9c43df58b16264e6329ed9615ea3a0f211061fde263184d13aeb538fe",
 "manifest.json":"b01428f36931b66564e69f9c87e66f1667b1cb5ca47a5bdcc713cbaa018765cb",
 "plan.json":PLAN,
 "candidate.bundle":"16032ef25253ef4d4c8bae5bc768a7b38f303b988f12965dd2f0adf0f34b0dc4",
 "candidate.patch":"a1ba463957533bcc4feac98e7cc1094009cd1a610c1a0c5a84aafddf3f6a69ea",
 "bundle.zip":"d60d0a0029c55607699b45fab29912d8ff1d524840245d732ce622937d207cfb"}
INITIAL={"initial-manifest.json":"a4ecf291d3b55e9c9df1972363026861a66a96411662b29d16eb2c61da0f1a7c",
 "initial-bundle.zip":"ea56d697ae368c8f1c9aadce444b26dd35e333868c7806fcd839954db4f5bd49",
 "service.json":"3310c23c1ae58c87873a40317fdb04f320d211b4955f09217316dc02e93e788c","plan.json":PLAN}
PACKAGE=r.PACKAGE|{"continuance/public-discovery110.json":"continuance/public-discovery110.json"}

def main():
    a=argparse.ArgumentParser()
    for k in ("repo","initial","artifact","out"):a.add_argument("--"+k,type=Path,required=True)
    a.add_argument("--image",required=True);q=a.parse_args()
    raw={n:r.read(q.artifact/n,h) for n,h in PINS.items()}
    initial={n:r.read(q.initial/n,h) for n,h in INITIAL.items()}
    require(raw["plan.json"]==initial["plan.json"],"same exact installed-worker proposal")
    require(r.oid(q.repo,PARENT+"^{tree}")==PTREE,"source tree")
    git(q.repo,"bundle","verify",str(q.artifact/"candidate.bundle"))
    heads=git(q.repo,"bundle","list-heads",str(q.artifact/"candidate.bundle")).decode().splitlines()
    require(heads==[CAND+" refs/heads/review/synchrony-frozen"],"exact frozen bundle ref")
    git(q.repo,"fetch","--no-tags","--",str(q.artifact/"candidate.bundle"),"refs/heads/review/synchrony-frozen")
    require(r.oid(q.repo,"FETCH_HEAD")==CAND and r.oid(q.repo,CAND+"^{tree}")==TREE,"exact frozen candidate")
    plan,selected,before,after=r.selected(q.repo,PARENT,raw["plan.json"])
    require(blob(q.repo,CAND,"waypoints.py")==after,"reconstructed candidate bytes")
    m=v.parse(initial["initial-manifest.json"]);s=v.parse(initial["service.json"])
    require(s["source"]==PARENT and s["profile"]=="synchrony-dual" and s["candidate"]==s["plan_sha256"]==PLAN and s["worker_pid"]==plan["pid"] and s["production_authorized"] is False and s["owner_activated"] is False,"actual supervisor witness")
    require(s["runtime"]["ready"] is True and s["runtime"]["model_sha256"]==r.MODEL,"prior runtime/model witness")
    require(m["commit"]==PARENT and m["tree"]==PTREE and m["sequence"]==401 and plan["manifest_sha256"]==INITIAL["initial-manifest.json"] and plan["worker_sha256"]==m["files"]["continuance_worker108.py"]["sha256"],"parent installation identity")
    for path,expected in r.PUBLIC.items():require(r.oid(q.repo,PARENT+":"+path)==expected,"frozen public source")
    lock=v.canon(dict(python_abi=sys.implementation.cache_tag,torch="2.6.0+cpu"))
    require(sha(lock)=="c05a9caa840b17fddcceead70b1280647f2b2bab47c8144c055ef41e7599bd5f","dependency lock")
    files={n:package_source(q.repo,PARENT,PARENT,path) for n,path in PACKAGE.items()}|{"dependency-lock.json":lock}
    require(r.build.build(files,401,PARENT,PTREE,m["not_before"])==(initial["initial-manifest.json"],initial["initial-bundle.zip"]),"exact initial package")
    ident,negative=r.structural(q.repo,PARENT,CAND,raw["plan.json"],raw["candidate.patch"],selected)
    freeze=v.parse(raw["freeze.json"])
    require(freeze=={k:ident[k] for k in ("parent","parent_tree","candidate","candidate_tree","patch_sha256","plan_sha256")}|{"scope":selected["preimages"]},"exact frozen identity")
    require(ident==v.parse(raw["identity.json"]),"independent structural receipt equality")
    package=verify_package(q.repo,ident,raw["manifest.json"],raw["bundle.zip"],PACKAGE,{"dependency-lock.json":lock},m["not_before"])
    require(package==v.parse(raw["package.json"]),"independent package receipt equality")
    cfiles={n:package_source(q.repo,PARENT,CAND,path) for n,path in PACKAGE.items()}|{"dependency-lock.json":lock}
    require(r.build.build(cfiles,402,CAND,TREE,m["not_before"])==(raw["manifest.json"],raw["bundle.zip"]),"exact candidate package reproducibility")
    with tempfile.TemporaryDirectory() as t:
        probe=Path(t);probe.chmod(0o755)
        shutil.copyfile(r.ROOT/"continuance_independent110.py",probe/"probe.py")
        for name,path in (("continuance_public110.py","continuance_public110.py"),("public-discovery110.json","continuance/public-discovery110.json")):
            (probe/name).write_bytes(blob(q.repo,r.W3,path))
        b=r.independent(q.repo,PARENT,probe,q.image);after_obs=r.independent(q.repo,CAND,probe,q.image)
    behavior=r.acceptance(b,after_obs,"a")
    full=r.regress(q.repo,CAND,q.image)
    q.out.mkdir()
    for n in ("manifest.json","bundle.zip","candidate.bundle","candidate.patch","plan.json"):
        (q.out/n).write_bytes(raw[n])
    (q.out/"dependency-lock.json").write_bytes(lock)
    rec=dict(format="naroth-independent-evidence-v1",parent=PARENT,parent_tree=PTREE,candidate=CAND,candidate_tree=TREE,
             patch_sha256=PINS["candidate.patch"],plan_sha256=PLAN,scope=["waypoints.py"],structural_verified=True,semantic_verified=True,
             production_authorized=False,manifest_sha256=PINS["manifest.json"],bundle_sha256=PINS["bundle.zip"],
             git_bundle_sha256=PINS["candidate.bundle"],model_sha256=r.MODEL,dependencies_sha256=sha(lock),sequence=402,
             negative_controls=negative,**behavior,**full,package=package,source_artifact=15559454321,supervisor_artifact=15559349371,
             image=q.image,limits=["Post-freeze independent cases, not adversarially secret.","First descendant-path repair only; lexical family is not repaired in this candidate.","Fixture review, not activation or owner decision."])
    r.write(q.out/"evidence.json",rec);r.write(q.out/"observations.json",dict(baseline=b,candidate=after_obs))
    print("W3_DUAL_SUPERVISOR "+json.dumps(rec,sort_keys=True),flush=True)

if __name__=="__main__":main()
