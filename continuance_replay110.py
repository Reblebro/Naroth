"""Replay frozen supervisor and W2 artifacts. External review only, no signing."""
import argparse,difflib,hashlib,io,json,os,shutil,subprocess,sys,tempfile,zipfile
from pathlib import Path
from continuance_judge109 import git,blob,verify_candidate,sha,require,Refused
from continuance_package110 import verify_package, package_source
from perpetuity import verify as v
import selfdev_import97 as forge, autogenesis_worker104 as inherited
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"perpetuity"))
import build
PARENT="517c8cbae38ca4306ae06b872e703593d9b29d10"
PTREE="6d44041882bb52f18c311c25f803b2d979517b9f"
W2="4a4b9d69af99fe49c306571ad3b58b1501209d05"
W3="9ad848516f9f946913c2a27e4af2ba8f1ccb5fd8"
MODEL="814bc35a930cf583de601eff0efaf2fa3bd6269e8aad75352eb926f5e0e40707"
PUBLIC={"continuance/public-diagnostic110.json":"6b400b571d4a1bfd7e8898917c7e81de5be13ad2","continuance_public110.py":"0ce77556cb2e927b87de23837b83962f779cd25a","continuance/public-discovery110.json":"75054dff33314ba8eed19a5cc7c7c0d8a65da962"}
NORMAL_FILES=("continuance_worker108.py","continuance_probe108.py","continuance/protocol.json","autogenesis_ledger104.py","genesis_cogs105.py","genesis_edits105.py","project_structure.py","self_develop96.py","seth_code91.py","topics.py","waypoints.py","settings.py","native.py","hardware.py","continuance_discovery110.py","continuance_public110.py","continuance/public-diagnostic110.json")
PACKAGE={n:n for n in NORMAL_FILES}|{"runtime.py":"perpetuity/runtime.py","engine.py":"perpetuity/engine.py"}
DUAL_FILES={"continuance_discovery110.py","continuance_worker108.py","continuance_probe108.py","genesis_cogs105.py","genesis_edits105.py","autogenesis_ledger104.py","project_structure.py","self_develop96.py","seth_code91.py","topics.py","waypoints.py","settings.py",*PUBLIC}
def read(p,h=None):
    raw=p.read_bytes()
    require(len(raw)<=32*1024*1024 and (h is None or sha(raw)==h),"artifact digest")
    return raw
def oid(repo,ref="HEAD"):
    return git(repo,"rev-parse",ref).decode().strip()
def obj(raw):
    return v.parse(raw)
def canon_digest(x):
    return sha(json.dumps(x,sort_keys=True,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode())
def selected(repo,parent,raw):
    p=obj(raw)
    require(p["format"]=="continuance-plan-v1" and p["source"]==parent and p["tree"]==oid(repo,parent+"^{tree}") and p["phase"]=="awaiting_review" and p["production_authorized"] is False,"plan envelope")
    require(set(p["events"])=={"reproduced","planned","proposed","tested","awaiting_review"},"plan events")
    s=p["events"]["tested"]["selected"]
    require(s["scope"]==["waypoints.py"] and set(s["changes"])==set(s["preimages"])==set(s["postimages"])=={"waypoints.py"} and s["production_authorized"] is False,"frozen scope")
    before=blob(repo,parent,"waypoints.py");require(sha(before)==s["preimages"]["waypoints.py"],"preimage")
    ops=s["operations"];require(type(ops) is list and 1<=len(ops)<=4,"operation count")
    data=before;end=len(data)
    for o in sorted(ops,key=lambda x:x["start"],reverse=True):
        require(o in p["events"]["proposed"]["operations"] and o["path"]=="waypoints.py" and o["source_sha256"]==sha(before) and o["id"]==canon_digest({k:z for k,z in o.items() if k!="id"}),"operation identity")
        a,b=o["start"],o["end"]
        require(type(a) is int and type(b) is int and 0<=a<b<=end and before[a:b]==o["preimage"].encode(),"operation preimage")
        data=data[:a]+o["replacement"].encode()+data[b:];end=a
    require(data==s["changes"]["waypoints.py"].encode() and sha(data)==s["postimages"]["waypoints.py"],"postimage")
    compile(data,"waypoints.py","exec")
    return p,s,before,data
def patch_bytes(before,after):
    return "".join(difflib.unified_diff(before.decode().splitlines(True),after.decode().splitlines(True),fromfile="a/waypoints.py",tofile="b/waypoints.py")).encode()
def independent(repo,rev,probe,image):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);root.chmod(0o755)
        for n in ("waypoints.py","settings.py"):(root/n).write_bytes(blob(repo,rev,n))
        cmd=["docker","run","--rm","--pull","never","--network","none","--read-only","--cap-drop","ALL","--security-opt","no-new-privileges","--pids-limit","64","--memory","256m","--memory-swap","256m","--cpus","1","--user","65534:65534","--ipc","none","--tmpfs","/tmp:rw,noexec,nosuid,nodev,size=32m","--mount",f"type=bind,source={root},target=/work,readonly","--mount",f"type=bind,source={probe},target=/checks,readonly",image,"timeout","-k","2s","30s","python","-I","-B","/checks/probe.py"]
        r=subprocess.run(cmd,capture_output=True,timeout=45,check=True)
        lines=[x for x in r.stdout.splitlines() if x.startswith(b"W3_OBS ")]
        require(len(lines)==1,"behavior receipt")
        q=obj(lines[0][7:])
        require(set(q)=={"public_a","public_b","independent_a","independent_b"},"case schema")
        for k,n in (("public_a",1),("public_b",5),("independent_a",4),("independent_b",10)):
            require(type(q[k]) is list and len(q[k])==n and all(type(x) is bool for x in q[k]),"case count")
        return q
def acceptance(before,after,family):
    keys=("public_"+family,"independent_"+family)
    b=[x for k in keys for x in before[k]];a=[x for k in keys for x in after[k]]
    require(not all(b) and all(a) and not any(x and not y for x,y in zip(b,a)),"candidate behavioral failure")
    # Other family must not regress; A remains corrected across B.
    other="b" if family=="a" else "a"
    require(all(not x or y for k in ("public_"+other,"independent_"+other) for x,y in zip(before[k],after[k])),"cross-family regression")
    return dict(baseline={"passed":sum(b),"total":len(b)},candidate_result={"passed":sum(a),"total":len(a)},public=[sum(before[keys[0]]),sum(after[keys[0]]),len(after[keys[0]])],independent=[sum(before[keys[1]]),sum(after[keys[1]]),len(after[keys[1]])])
def regress(repo,rev,image):
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)/"source"
        git(repo,"worktree","add","--detach",str(work),rev)
        try:
            counts=forge.full_tests(work,image,profile="current")["receipt"]["counts"]
            extra=inherited.extra_regression(work,image)
            require(sum(counts.values())>=193 and extra["count"]>=13,"inherited incomplete")
            return dict(regressions={"passed":sum(counts.values()),"total":sum(counts.values())},crash_frames={"passed":extra["count"],"total":extra["count"]},counts=counts)
        finally:git(repo,"worktree","remove","--force",str(work))
def structural(repo,parent,cand,raw,patch,s):
    frozen=dict(parent=parent,parent_tree=oid(repo,parent+"^{tree}"),candidate=cand,candidate_tree=oid(repo,cand+"^{tree}"),scope=s["preimages"],patch_sha256=sha(patch),plan_sha256=sha(raw))
    receipt=verify_candidate(repo,frozen,patch,raw)
    require(sha(blob(repo,cand,"waypoints.py"))==s["postimages"]["waypoints.py"],"candidate postimage")
    # Adversarial negative controls against the actual frozen candidate.
    neg=0
    for change,pp,plan in [({"patch_sha256":"0"*64},patch,raw),({"candidate_tree":"0"*40},patch,raw),({"scope":{"waypoints.py":"0"*64}},patch,raw),({},patch,raw+b" "),({},patch+b"x",raw)]:
        try:verify_candidate(repo,dict(frozen,**change),pp,plan)
        except Refused:neg+=1
        else:raise ValueError("negative control admitted")
    return receipt,{"passed":neg,"total":5}
def write(path,value):
    path.write_bytes(v.canon(value))
def normal(repo,folder,out,probe,image):
    raw=read(folder/"plan.json","ebe7e53750ec8e98f9b718bc8c6338243346f03ae63aa6cc14a8067d67a780aa")
    ir=read(folder/"initial-manifest.json","8e714deafa2839cbc1af416b03146af36d91b75cb21bc4f4bf90ea13d3ea2d69")
    ib=read(folder/"initial-bundle.zip","0dcd2a45370aaf7f0fb9b2e9b314d4a369c6243954ee3785f82ea0bf585a21a2")
    service=obj(read(folder/"service.json","58ef5359afb16b4734c1b7ee0829367433f6db3a4c7fb1681b06209308db165a"))
    p,s,before,after=selected(repo,PARENT,raw)
    require(service["source"]==PARENT and service["candidate"]==sha(raw) and service["worker_pid"]==p["pid"] and service["production_authorized"] is False,"supervisor identity")
    m=obj(ir);require(m["commit"]==PARENT and m["tree"]==PTREE and p["manifest_sha256"]==sha(ir) and m["sequence"]==401 and p["worker_sha256"]==m["files"]["continuance_worker108.py"]["sha256"],"initial slot identity")
    require(oid(repo,PARENT+"^{tree}")==PTREE,"initial source tree")
    files={n:package_source(repo,PARENT,PARENT,path) for n,path in PACKAGE.items()}
    # The initial dependency lock is generated from the trusted runtime ABI.
    lock=v.canon(dict(python_abi=sys.implementation.cache_tag,torch="2.6.0+cpu"))
    files["dependency-lock.json"]=lock
    require(build.build(files,401,PARENT,PTREE,m["not_before"])==(ir,ib),"exact initial package reconstruction")
    patch=patch_bytes(before,after)
    with tempfile.TemporaryDirectory() as temp:
        work=Path(temp)/"candidate";git(repo,"worktree","add","--detach",str(work),PARENT)
        try:
            (work/"waypoints.py").write_bytes(after)
            git(work,"add","--","waypoints.py")
            git(work,"-c","user.name=Naroth independent review","-c","user.email=review@invalid","commit","--no-gpg-sign","-m","Reconstruct frozen installed-worker proposal "+sha(raw))
            cand=oid(work)
            ident,negative=structural(repo,PARENT,cand,raw,patch,s)
            cfiles={n:package_source(repo,PARENT,cand,path) for n,path in PACKAGE.items()}|{"dependency-lock.json":lock}
            manifest,bundle=build.build(cfiles,402,cand,ident["candidate_tree"],m["not_before"])
            pkg=verify_package(repo,ident,manifest,bundle,PACKAGE,{"dependency-lock.json":lock},m["not_before"])
            require(build.build(cfiles,402,cand,ident["candidate_tree"],m["not_before"])==(manifest,bundle),"candidate reproducibility")
            b=independent(repo,PARENT,probe,image);a=independent(repo,cand,probe,image)
            behavior=acceptance(b,a,"a");full=regress(repo,cand,image)
            out.mkdir()
            for name,data in (("plan.json",raw),("candidate.patch",patch),("manifest.json",manifest),("bundle.zip",bundle),("dependency-lock.json",lock)):(out/name).write_bytes(data)
            git(work,"bundle","create",str(out/"candidate.bundle"),"HEAD","^"+PARENT)
            rec=dict(format="naroth-independent-evidence-v1",parent=PARENT,parent_tree=PTREE,candidate=cand,candidate_tree=ident["candidate_tree"],patch_sha256=sha(patch),plan_sha256=sha(raw),scope=["waypoints.py"],structural_verified=True,semantic_verified=True,production_authorized=False,manifest_sha256=sha(manifest),bundle_sha256=sha(bundle),git_bundle_sha256=sha((out/"candidate.bundle").read_bytes()),model_sha256=MODEL,dependencies_sha256=sha(lock),sequence=402,negative_controls=negative,**behavior,**full,package=pkg,source_artifact=15551420765,image=image,limits=["Independent post-freeze cases; not secret or adversarially isolated from repository readers.","Only descendant non-UTF8 path family, not invalid UTF8 root paths.","External review only; no signed decision, migration policy binding or activation."])
            write(out/"evidence.json",rec);write(out/"observations.json",dict(baseline=b,candidate=a))
            print("W3_NORMAL "+json.dumps(rec,sort_keys=True),flush=True)
        finally:git(repo,"worktree","remove","--force",str(work))
def dual(repo,folder,out,probe,image):
    out.mkdir();chain=obj(read(folder/"chain.json","de85dddf9ffea2c18703961e730b10136085a82d85f519074ce7da30b7f01547"))
    require(chain["ledger_tasks"]==3 and chain["ledger_events"]==15 and chain["production_authorized"] is False,"chain receipt")
    pins=[("a","9930e9e638e83dffc4da0f339b30e19b2f701c03","ffdbf333cd9f96b30bca677f5c4b3d591d326cdd","82d1ac58a5b6d72c99c26835adb2f886abf46a46feeb5240c433b8761310f67d","b9c7fb01b3c8ce6600d992c8fa7fd1f9b67e50a15545bec3ba91433b35876e09","2819fe71c807e2eecf1fe889ac4ea41978fc0e6df40d892b2d8b22f674e421e1","0fb9e209e7f5f699b97f773da3ff3d829e0f4ec5c09b286fb9ae88a415713866"),("b","ffdbf333cd9f96b30bca677f5c4b3d591d326cdd","5760a4ff472a26430da74f3cca7886aef859e608","6fc77b1cea18b23b1f9ec1eaa794a5a51283932575e21cab1821c7a25c954df3","c85b2e68a9e30cbe63e31574a93ae31394d66e3f815e0a63e1d5006857a43146","e582b25db508e4bfd20309fb4df020f40d917d6c0fc4a150dc9d9fab6003315b","a93606b57bf3ac6cab8f54579f2e07ab519475a3692d057d5f8d5115845e49c4")]
    for idx,(family,parent,cand,bh,ph,dh,mh) in enumerate(pins):
        f=folder/("generation-"+family)
        read(f/"candidate.bundle",bh);raw=read(f/"plan.json",ph);patch=read(f/"candidate.patch",dh);mr=read(f/"manifest.json",mh)
        receipt=obj(read(f/"receipt.json"));require(receipt==chain["generations"][idx] and receipt["candidate"]==cand and receipt["parent"]==parent and receipt["worker_source"]==W2,"W2 witness identity")
        git(repo,"bundle","verify",str(f/"candidate.bundle"))
        git(repo,"fetch","--no-tags","--",str(f/"candidate.bundle"),"HEAD")
        require(oid(repo,"FETCH_HEAD")==cand and oid(repo,cand+"^{tree}")==receipt["candidate_tree"] and oid(repo,parent+"^{tree}")==receipt["parent_tree"],"bundle exact ancestry")
        if family=="a":
            require(git(repo,"rev-list","--parents","-n","1",parent).decode().split()==[parent,W2],"fixture parent")
            require(set(git(repo,"diff","--name-only",W2,parent).decode().splitlines())==set(PUBLIC),"fixture scope")
            for path,expected in PUBLIC.items():require(oid(repo,parent+":"+path)==expected,"public blob")
        p,s,before,after=selected(repo,parent,raw)
        require(patch==patch_bytes(before,after),"exact emitted patch")
        m=obj(mr);require(m["commit"]==parent and m["tree"]==receipt["parent_tree"] and p["manifest_sha256"]==sha(mr) and set(m["files"])==DUAL_FILES,"unsigned slot identity")
        for name,meta in m["files"].items():
            data=blob(repo,parent,name);require(meta==dict(size=len(data),sha256=sha(data)),"unsigned slot file")
        ident,negative=structural(repo,parent,cand,raw,patch,s)
        b=independent(repo,parent,probe,image);a=independent(repo,cand,probe,image)
        behavior=acceptance(b,a,family);full=regress(repo,cand,image)
        result=dict(format="naroth-independent-dual-fixture-v1",identity=ident,source_artifact=15549963159,git_bundle_sha256=bh,parent_manifest_sha256=mh,semantic_verified=True,production_authorized=False,negative_controls=negative,**behavior,**full,limits=["Unsigned manually reconstructed fixture chain, not installed activation.","Independent post-freeze cases, not secret holdout.","No release package or signing authority."])
        write(out/("generation-"+family+".json"),result);write(out/("observations-"+family+".json"),dict(baseline=b,candidate=a))
        print("W3_DUAL "+json.dumps(result,sort_keys=True),flush=True)
def main():
    p=argparse.ArgumentParser()
    for k in ("repo","artifact","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--image",required=True);p.add_argument("--kind",choices=("normal","dual"),required=True);a=p.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        checks=Path(tmp);checks.chmod(0o755)
        shutil.copyfile(ROOT/"continuance_independent110.py",checks/"probe.py")
        for name,path in (("continuance_public110.py","continuance_public110.py"),("public-discovery110.json","continuance/public-discovery110.json")):
            raw=blob(a.repo,W3,path);require(oid(a.repo,W3+":"+path)==PUBLIC[path],"frozen public probe")
            (checks/name).write_bytes(raw)
        (normal if a.kind=="normal" else dual)(a.repo,a.artifact,a.out,checks,a.image)
if __name__=="__main__":main()
