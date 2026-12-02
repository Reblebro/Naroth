"""Three natural public families, retained ledger, then corrected-source abstention.

This is an unsigned cumulative compatibility fixture, not a new independent
candidate verdict, signed activation or the actual frozen A/B/C lineage.
All edits originate in the manifest-bound installed worker.
"""
import difflib,hashlib,json,os,shutil,sqlite3,subprocess,sys,tempfile
from pathlib import Path
import genesis_cogs105 as g
ROOT=Path(__file__).resolve().parent
W3="18a4288784fd484f7a8331ec71a8f8d4e267fadd"
PUBLIC={"continuance/public-diagnostic110.json":"6b400b571d4a1bfd7e8898917c7e81de5be13ad2",
        "continuance_public110.py":"0ce77556cb2e927b87de23837b83962f779cd25a",
        "continuance/public-discovery110.json":"75054dff33314ba8eed19a5cc7c7c0d8a65da962",
        "continuance/public-revision-provenance111.json":"7710be5104531eab74dabf37201949d6b2891e40"}
FILES=["continuance_discovery110.py","continuance_worker108.py","continuance_probe108.py",
       "genesis_cogs105.py","genesis_edits105.py","autogenesis_ledger104.py","project_structure.py",
       "self_develop96.py","seth_code91.py","topics.py","waypoints.py","task_memory.py","settings.py",*PUBLIC]
def sha(b):return hashlib.sha256(b).hexdigest()
def git(root,*args,data=None):return subprocess.check_output(["git","-C",str(root),*args],input=data,timeout=30)
def oid(root,ref="HEAD"):return git(root,"rev-parse",ref).decode().strip()
def commit(root,msg):git(root,"-c","user.name=Naroth disposable fixture","-c","user.email=fixture@invalid","commit","--no-gpg-sign","-m",msg)

def run_worker(repo,slot,state,out,image):
    slot.mkdir();out.mkdir();parent=oid(repo);tree=oid(repo,"HEAD^{tree}");files={}
    for p in FILES:
        raw=git(repo,"show","HEAD:"+p);dest=slot/p;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
        files[p]={"sha256":sha(raw),"size":len(raw)}
    manifest={"commit":parent,"tree":tree,"files":files}
    (slot/"manifest.json").write_text(json.dumps(manifest,sort_keys=True))
    plan_path=out/"plan.json"
    subprocess.run([sys.executable,"-B",str(slot/"continuance_worker108.py"),"--state",str(state),"--out",str(plan_path),"--image",image],check=True,timeout=100,cwd=slot)
    raw=plan_path.read_bytes();plan=json.loads(raw)
    assert plan["source"]==parent and plan["tree"]==tree and plan["phase"]=="awaiting_review" and plan["production_authorized"] is False
    assert all(sha((slot/p).read_bytes())==h["sha256"] for p,h in files.items())
    shutil.copyfile(slot/"manifest.json",out/"manifest.json")
    return plan,raw

def generation(repo,slot,state,out,image,label,expected,prior,control_sizes,scope):
    plan,raw=run_worker(repo,slot,state,out,image)
    ev=plan["events"];baseline=ev["reproduced"]["baseline"];tested=ev["tested"]
    assert (baseline["passed"],baseline["total"])==expected and len(plan["prior_tasks"])==prior
    selected=tested["selected"];assert selected and selected["scope"]==scope
    final=tested["attempts"][-1];assert final["status"]=="public-pass" and final["observation"]["passed"]==expected[1]
    controls=final["controls"]
    assert sorted(x["total"] for x in controls)==sorted(control_sizes),controls
    assert all(x["status"]=="preserved" and x["passed"]==x["total"] for x in controls)
    if len(scope)==2:
        partial=selected["partial_witnesses"];assert partial["individually_failed"] and partial["complementary"]
        assert [x["passed"] for x in partial["halves"]]==[3,3]
    patch=[]
    for p,s in selected["changes"].items():
        before=git(repo,"show","HEAD:"+p)
        assert sha(before)==selected["preimages"][p] and sha(s.encode())==selected["postimages"][p]
        patch.extend(difflib.unified_diff(before.decode().splitlines(True),s.splitlines(True),fromfile="a/"+p,tofile="b/"+p))
        (repo/p).write_bytes(s.encode())
    patch_bytes="".join(patch).encode();(out/"candidate.patch").write_bytes(patch_bytes)
    git(repo,"add","--",*scope);commit(repo,"Disposable cumulative "+label+" worker proposal")
    candidate=oid(repo);tree=oid(repo,"HEAD^{tree}")
    assert oid(repo,"HEAD^")==plan["source"] and git(repo,"diff","--name-only",plan["source"],candidate).decode().splitlines()==scope
    assert not git(repo,"diff","--summary",plan["source"],candidate)
    result=dict(label=label,parent=plan["source"],candidate=candidate,tree=tree,task=plan["task"],prior_tasks=plan["prior_tasks"],
                baseline=expected[0],after=expected[1],total=expected[1],attempts=len(tested["attempts"]),
                preserved=control_sizes,scope=scope,kinds=[x["kind"] for x in selected["operations"]],
                plan_sha256=sha(raw),patch_sha256=sha(patch_bytes),seconds=plan["elapsed"])
    if len(scope)==2:result["partial_witnesses"]=selected["partial_witnesses"]
    (out/"receipt.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print("W2_RECURSIVE_GENERATION "+json.dumps(result,sort_keys=True),flush=True)
    return result

def main():
    image=os.environ["NAROTH_W2_IMAGE"]
    out=ROOT/"w2-evidence"/"recursive-compatibility";out.mkdir(parents=True)
    initial=oid(ROOT);initial_tree=oid(ROOT,"HEAD^{tree}")
    with tempfile.TemporaryDirectory(prefix="naroth-recursive-public-") as tmp:
        tmp=Path(tmp);repo=tmp/"fixture";state=tmp/"state";state.mkdir()
        git(ROOT,"worktree","add","--detach",str(repo),initial)
        try:
            for p,blob in PUBLIC.items():
                raw=git(ROOT,"show",W3+":"+p);assert git(ROOT,"hash-object","--stdin",data=raw).decode().strip()==blob
                dest=repo/p;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
            git(repo,"add","--",*PUBLIC);commit(repo,"Disposable fixture: exact three independent public contracts")
            assert oid(repo,"HEAD^")==initial
            assert oid(repo,"HEAD:waypoints.py")=="70194aa65a48910d7d191829f0cbe8fbbf03015f"
            assert oid(repo,"HEAD:task_memory.py")=="6bde77b2d7b0e4bb3de791ef5293860f96306013"
            a=generation(repo,tmp/"slot-a",state,out/"a",image,"A",(0,1),0,[3,2],["waypoints.py"])
            b=generation(repo,tmp/"slot-b",state,out/"b",image,"B",(3,5),1,[1,2],["waypoints.py"])
            c=generation(repo,tmp/"slot-c",state,out/"c",image,"C",(2,4),2,[1,5],["task_memory.py","waypoints.py"])
            assert b["parent"]==a["candidate"] and c["parent"]==b["candidate"]
            assert a["kinds"]==["path-text-guard"] and b["kinds"]==["sequence-consumer"]
            assert set(c["kinds"])=={"identity-scalar-guard","identity-collection-guard"}
            plan,raw=run_worker(repo,tmp/"slot-clean",state,out/"abstention",image)
            assert plan["source"]==c["candidate"] and len(plan["prior_tasks"])==2
            assert plan["events"]["reproduced"]["baseline"]["passed"]==4
            assert plan["events"]["tested"]["status"]=="abstained" and plan["events"]["tested"]["selected"] is None
            assert plan["events"]["tested"]["reason"]=="all_public_pass" and not plan["events"]["tested"]["attempts"]
            import autogenesis_ledger104 as l
            with l.connect(state/"tasks.sqlite") as db:
                task_count=db.execute("SELECT count(*) FROM dev_tasks").fetchone()[0]
                event_count=db.execute("SELECT count(*) FROM dev_events").fetchone()[0]
                passes=[]
                for task in plan["prior_tasks"]+[plan["task"]]:
                    _,phase,events,_=l.task(db,task)
                    assert phase=="awaiting_review" and events["tested"]["reason"]=="all_public_pass" and not events["tested"]["attempts"]
                    passes.append(events["reproduced"]["baseline"]["passed"])
                assert passes==[1,5,4],passes
            assert task_count==9 and event_count==45
            git(repo,"bundle","create",str(out/"chain.bundle"),"HEAD","^"+initial)
            git(ROOT,"bundle","verify",str(out/"chain.bundle"))
            result=dict(format="naroth-three-family-public-compatibility-v1",worker_source=initial,worker_tree=initial_tree,
                        generations=[a,b,c],clean_profile_passes=passes,clean_attempts=0,ledger_tasks=task_count,ledger_events=event_count,
                        bundle_sha256=sha((out/"chain.bundle").read_bytes()),abstention_plan_sha256=sha(raw),fixture_only=True,
                        independent_candidate_verified=False,signature_verified=False,production_authorized=False)
            (out/"chain.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
            print("W2_RECURSIVE_COMPATIBILITY "+json.dumps(dict(generations=[x["candidate"] for x in (a,b,c)],
                 parent_links=True,clean_profile_passes=passes,clean_attempts=0,ledger_tasks=task_count,ledger_events=event_count,
                 signature_verified=False)),flush=True)
        finally:git(ROOT,"worktree","remove","--force",str(repo))
    assert oid(ROOT)==initial and oid(ROOT,"HEAD^{tree}")==initial_tree
if __name__=="__main__":main()
