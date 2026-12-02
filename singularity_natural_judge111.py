"""Independent frozen natural cross-file candidate replay. No repair search."""
import argparse,hashlib,json,subprocess,tempfile,shutil,time
from pathlib import Path
from continuance_judge109 import blob,git,sha,require,verify_candidate
import continuance_replay110 as r
from singularity_judge111 import validate_plan
from perpetuity import verify as v
W2="0dc172d2e53b083335820f8210f7fd70474c8e27"
PARENT="2767cbb3094d20d0fbd9aa755913576d4fe24556"
CAND="50ec9c6876bdd01b05bc4bb169687de04ffac176"
SCOPE={"task_memory.py":"303623c00aead09d6d2aaf1bf74f39c6c473e9777f45390d28bbbef8697213c6","waypoints.py":"c8fbaa62dd706cbaa9274593dd05b74d2951ff0abbd8e5127ea05443f9a917b0"}
PINS={"candidate.bundle":"8d646819af3c2182f17aa9ccdc28d8c7280f3ceda0aa1c6f21c007690723c991","candidate.patch":"ddd1d0acd98fc4452a69a7491d9b84e12b07a4c8ad723dd82f1e41b57bbb905d","manifest.json":"7097149eff06d0f2b0bcc6d8a020ccf98fc945c9c25b48c2d5858c769ea684a3","plan.json":"dcea3474be12d718211598a7003b92caad2613b767cdf78fa7de3b262fa9b361","provenance.json":"07d2becfdf76263fca0d60a4eed189fd9e339b9796554da0b620c16a1e061867","public.json":"44558efb1b1c49f1acfa7b3ef21cefb3fb842f0aafb0c8a4d7bad932273b95c7","receipt.json":"cc3780b85b47b9495445573f0f6b1f849a4cc1afc8b3791037a2da4f48c774f2"}
PROBE=r'''import json, tempfile, sys
from pathlib import Path
sys.path.insert(0,"/work")
import waypoints as w,task_memory as m
from public_probe import run
def test():
    with tempfile.TemporaryDirectory() as t:
        p=Path(t);root=p/"project";root.mkdir()
        file=root/"unique.py";file.write_text("value=9\n")
        i=p/"index.db";db=p/"task.db";w.index(i,root)
        rid=w.search(i,root,"value")[0]["revision"]
        tid=m.create(db,root,"Independent","Preserve historical evidence")
        def refused(fn,kind):
            try:fn()
            except Exception as e:return type(e).__name__==kind
            return False
        direct=[refused(lambda x=x:w.revision(i,x),"ValueError") for x in (False,True,1.0,"1",0,-1,None)]
        c=m.save(db,i,tid,"valid","next",[rid])
        before=m.show(db,i,tid)
        collections=[]
        for invalid in ([True,rid],[rid,True],[float(rid),rid],[rid,float(rid)],[str(rid),rid],[0,rid],[-1,rid]):
            ok=refused(lambda:m.save(db,i,tid,"invalid","next",iter(invalid)),"ValueError")
            collections.append(ok and m.show(db,i,tid)==before)
        controls=[w.revision(i,rid)["body"]=="value=9\n",m.save(db,i,tid,"valid","next",iter([rid,rid]))==c,
                  refused(lambda:w.revision(i,9999),"KeyError"),
                  refused(lambda:m.save(db,i,tid,"missing","next",[9999]),"KeyError"),
                  m.show(db,i,tid)==before]
        file.write_text("value=10\n");w.index(i,root)
        controls.extend([w.revision(i,rid)["body"]=="value=9\n",m.show(db,i,tid)["checkpoints"][0]["evidence"][0]["indexed_status"]=="changed"])
        return direct+collections+controls
public=[run(row) for row in json.loads(Path("/checks/public.json").read_text())["public"]]
print("W3_NATURAL "+json.dumps({"public":public,"independent":test()}),flush=True)
'''
def observe(repo,folder,image,modified):
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp);work=d/"work";check=d/"checks";work.mkdir();check.mkdir()
        for name in (*SCOPE,"settings.py"):
            (work/name).write_bytes(blob(repo,CAND if name in modified else PARENT,name))
        (check/"probe.py").write_text(PROBE);(check/"public.json").write_bytes((folder/"public.json").read_bytes())
        shutil.copyfile(Path(__file__).with_name("singularity_public_ids111.py"),check/"public_probe.py")
        cmd=["docker","run","--rm","--pull","never","--network","none","--read-only","--cap-drop","ALL","--security-opt","no-new-privileges","--pids-limit","64","--memory","256m","--memory-swap","256m","--cpus","1","--user","65534:65534","--ipc","none","--tmpfs","/tmp:rw,noexec,nosuid,nodev,size=32m","--mount",f"type=bind,source={work},target=/work,readonly","--mount",f"type=bind,source={check},target=/checks,readonly",image,"timeout","-k","2s","30s","python","-I","-B","/checks/probe.py"]
        # -I excludes script path; explicitly add trusted checks for public probe.
        cmd[-1:] = ["-c","import sys,runpy;sys.path.insert(0,'/checks');runpy.run_path('/checks/probe.py',run_name='__main__')"]
        p=subprocess.run(cmd,capture_output=True,check=True,timeout=45)
        rows=[x for x in p.stdout.splitlines() if x.startswith(b"W3_NATURAL ")]
        require(len(rows)==1,"exact observation receipt")
        q=json.loads(rows[0][11:])
        require(set(q)=={"public","independent"} and len(q["public"])==4 and len(q["independent"])==21 and all(type(x) is bool for x in q["public"]+q["independent"]),"case identity")
        return q
def main():
    p=argparse.ArgumentParser()
    for k in ("repo","folder","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--image",required=True);a=p.parse_args();repo=a.repo;folder=a.folder
    start=time.monotonic()
    require(set(x.name for x in folder.iterdir())==set(PINS),"exact fixture inventory")
    raw={k:v.read(folder/k,2*1024*1024) for k in PINS}
    require(all(sha(raw[k])==h for k,h in PINS.items()),"pinned member digests")
    git(repo,"bundle","verify",str(folder/"candidate.bundle"))
    require(git(repo,"bundle","list-heads",str(folder/"candidate.bundle")).decode().strip()==CAND+" HEAD","bundle head")
    git(repo,"fetch","--no-tags","--",str(folder/"candidate.bundle"),"HEAD")
    require(r.oid(repo,"FETCH_HEAD")==CAND and git(repo,"rev-list","--parents","-n","1",PARENT).decode().split()==[PARENT,W2],"exact ancestry")
    publicpath="continuance/public-revision-provenance111.json"
    require(set(git(repo,"diff","--name-only",W2,PARENT).decode().splitlines())=={publicpath},"parent only adds public contract")
    require(raw["public.json"]==blob(repo,PARENT,publicpath)==blob(repo,"18a4288784fd484f7a8331ec71a8f8d4e267fadd",publicpath),"independently frozen public bytes")
    provenance=json.loads(raw["provenance.json"])
    require(raw["provenance.json"]==blob(repo,"18a4288784fd484f7a8331ec71a8f8d4e267fadd","continuance/revision-provenance-source111.json"),"provenance bytes")
    for name,oid in provenance["source_blobs"].items():require(r.oid(repo,PARENT+":"+name)==oid,"natural preimage")
    f=dict(parent=PARENT,parent_tree="e1ce3181c8f66bd962dd28defe1b24ec1362bbd1",candidate=CAND,candidate_tree="a54285d91559dc7b061a9c2ccdef3d89f7506f60",scope=SCOPE,patch_sha256=PINS["candidate.patch"],plan_sha256=PINS["plan.json"])
    ident=verify_candidate(repo,f,raw["candidate.patch"],raw["plan.json"])
    plan,selected=validate_plan(repo,f,raw["plan.json"],set(SCOPE))
    require(len(selected["operations"])==2,"exact two operations")
    manifest=json.loads(raw["manifest.json"])
    require(manifest["commit"]==PARENT and manifest["tree"]==f["parent_tree"] and plan["manifest_sha256"]==PINS["manifest.json"] and plan["worker_sha256"]==manifest["files"]["continuance_worker108.py"]["sha256"],"unsigned runtime identity")
    for name,meta in manifest["files"].items():
        data=blob(repo,PARENT,name);require(meta==dict(size=len(data),sha256=sha(data)),"manifest file")
    configurations={"baseline":set(),"task_only":{"task_memory.py"},"waypoint_only":{"waypoints.py"},"joint":set(SCOPE)}
    obs={k:observe(repo,folder,a.image,x) for k,x in configurations.items()}
    print("W3_NATURAL_MASKS "+json.dumps(obs),flush=True)
    require([obs[k]["public"] for k in configurations]==[[False,False,True,True],[False,True,True,True],[True,False,True,True],[True,True,True,True]],"public complementary partials")
    require(all(obs["joint"]["independent"]) and not all(obs["task_only"]["independent"]) and not all(obs["waypoint_only"]["independent"]),"independent joint and partials")
    require(all(not x or y for x,y in zip(obs["baseline"]["independent"],obs["joint"]["independent"])),"preserved independent controls")
    full=r.regress(repo,CAND,a.image)
    result=dict(format="naroth-independent-natural-transaction-v1",identity=ident,semantic_verified=True,fixture_only=True,production_authorized=False,source_artifact=15563222067,member_sha256=PINS,image=a.image,observations=obs,**full,elapsed_seconds=round(time.monotonic()-start,6),limits=["Unsigned W2 fixture, not successor to actual activated B.","Independent repository-visible cases, not secret holdout.","No delivery approval or activation."])
    a.out.mkdir();v.record(a.out/"evidence.json",result)
    print("W3_NATURAL_ACCEPTED "+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
