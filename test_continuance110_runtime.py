"""Two consecutive unsigned manifest-bound worker generations; not activation.

W3 public files are exact frozen blobs. Each disposable source commit is built
from the preceding generated candidate; the persistent task store is retained.
No signer, supervisor, production release or owner state is involved.
"""
import difflib,hashlib,json,os,shutil,sqlite3,subprocess,sys,tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
W3="9ad848516f9f946913c2a27e4af2ba8f1ccb5fd8"
PUBLIC={"continuance/public-diagnostic110.json":"6b400b571d4a1bfd7e8898917c7e81de5be13ad2",
        "continuance_public110.py":"0ce77556cb2e927b87de23837b83962f779cd25a",
        "continuance/public-discovery110.json":"75054dff33314ba8eed19a5cc7c7c0d8a65da962"}
FILES=["continuance_discovery110.py","continuance_worker108.py","continuance_probe108.py","genesis_cogs105.py","genesis_edits105.py","autogenesis_ledger104.py","project_structure.py","self_develop96.py","seth_code91.py","topics.py","waypoints.py","settings.py",*PUBLIC]
def sha(data):return hashlib.sha256(data).hexdigest()
def git(root,*args,data=None):
    return subprocess.check_output(["git","-C",str(root),*args],input=data,timeout=30)
def identity(root):
    return tuple(git(root,"rev-parse",x).decode().strip() for x in ("HEAD","HEAD^{tree}"))
def commit(root,msg):
    git(root,"-c","user.name=Naroth W2 disposable fixture","-c","user.email=fixture@invalid","commit","--no-gpg-sign","-m",msg)
def generation(repo,slot,state,out,initial,expected,prior):
    out.mkdir();slot.mkdir()
    parent,tree=identity(repo);files={}
    for p in FILES:
        raw=git(repo,"show","HEAD:"+p);dest=slot/p;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
        files[p]={"sha256":sha(raw),"size":len(raw)}
    manifest={"commit":parent,"tree":tree,"files":files}
    (slot/"manifest.json").write_text(json.dumps(manifest,sort_keys=True))
    plan_path=out/"plan.json";image=os.environ["NAROTH_W2_IMAGE"]
    subprocess.run([sys.executable,"-B",str(slot/"continuance_worker108.py"),"--state",str(state),"--out",str(plan_path),"--image",image],check=True,timeout=100,cwd=slot)
    raw=plan_path.read_bytes();plan=json.loads(raw);tested=plan["events"]["tested"];baseline=plan["events"]["reproduced"]["baseline"]
    assert plan["source"]==parent and plan["tree"]==tree and plan["phase"]=="awaiting_review" and plan["production_authorized"] is False
    assert (baseline["passed"],baseline["total"])==expected and len(plan["prior_tasks"])==prior
    selected=tested["selected"];assert selected and selected["scope"]==["waypoints.py"]
    assert tested["attempts"][-1]["observation"]["passed"]==expected[1]
    causal=plan["events"]["planned"]["causal"]
    assert causal["trace"] in ("observed","partial") and causal["trace_sha256"]
    assert tested["attempts"][-1]["bindings"][0]["status"]=="executed-span"
    assert tested["attempts"][-1]["bindings"][0]["cases"]
    # A preserves B's three healthy controls; B preserves A's now-healthy
    # filesystem diagnostic using the same networkless observer.
    controls=tested["attempts"][-1]["controls"]
    assert len(controls)==1 and controls[0]["status"]=="preserved"
    assert controls[0]["passed"]==controls[0]["total"]==(3 if prior==0 else 1)
    assert set(plan["events"])=={"reproduced","planned","proposed","tested","awaiting_review"}
    assert all(sha((slot/p).read_bytes())==h["sha256"] for p,h in files.items())
    patch=[]
    for p,s in selected["changes"].items():
        before=git(repo,"show","HEAD:"+p)
        assert sha(before)==selected["preimages"][p] and sha(s.encode())==selected["postimages"][p]
        patch.extend(difflib.unified_diff(before.decode().splitlines(True),s.splitlines(True),fromfile="a/"+p,tofile="b/"+p))
        (repo/p).write_bytes(s.encode())
    patch_bytes="".join(patch).encode()
    (out/"candidate.patch").write_bytes(patch_bytes)
    git(repo,"add","--",*selected["scope"]);commit(repo,"Disposable runtime-originated public candidate")
    candidate,candidate_tree=identity(repo)
    assert git(repo,"rev-parse","HEAD^").decode().strip()==parent
    assert git(repo,"diff","--name-only",parent,candidate).decode().splitlines()==selected["scope"]
    git(repo,"bundle","create",str(out/"candidate.bundle"),"HEAD","^"+initial[0])
    git(ROOT,"bundle","verify",str(out/"candidate.bundle"))
    receipt=dict(format="naroth-w2-public-runtime-witness-v1",worker_source=initial[0],worker_tree=initial[1],parent=parent,parent_tree=tree,candidate=candidate,candidate_tree=candidate_tree,public_probe_commit=W3,public_blobs=PUBLIC,plan_sha256=sha(raw),patch_sha256=sha(patch_bytes),bundle_sha256=sha((out/"candidate.bundle").read_bytes()),manifest_sha256=sha((slot/"manifest.json").read_bytes()),scope=selected["preimages"],baseline=baseline["passed"],after=tested["attempts"][-1]["observation"]["passed"],total=expected[1],attempts=len(tested["attempts"]),worker_pid=plan["pid"],task=plan["task"],prior_tasks=plan["prior_tasks"],operation_kind=selected["operations"][0]["kind"],causal_trace=causal,causal_binding=tested["attempts"][-1]["bindings"][0],preserved_public_controls=[{k:v for k,v in x.items() if k!="observation"} for x in controls],elapsed=plan["elapsed"],image=image,fixture_only=True,signature_verified=False,semantic_verified=False,production_authorized=False)
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    shutil.copyfile(slot/"manifest.json",out/"manifest.json")
    print("W2_RUNTIME_WITNESS "+json.dumps(receipt,sort_keys=True),flush=True)
    return receipt
def main():
    out=ROOT/"w2-evidence";out.mkdir(exist_ok=True)
    initial=identity(ROOT)
    with tempfile.TemporaryDirectory(prefix="naroth-w2-runtime-") as tmp:
        tmp=Path(tmp);repo=tmp/"fixture";state=tmp/"state";state.mkdir()
        git(ROOT,"worktree","add","--detach",str(repo),initial[0])
        try:
            for p,blob in PUBLIC.items():
                raw=git(ROOT,"show",W3+":"+p)
                assert git(ROOT,"hash-object","--stdin",data=raw).decode().strip()==blob
                dest=repo/p;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
            git(repo,"add","--",*PUBLIC);commit(repo,"Disposable fixture: exact frozen public diagnostics")
            assert git(repo,"rev-parse","HEAD^").decode().strip()==initial[0]
            assert git(repo,"rev-parse","HEAD:waypoints.py").decode().strip()=="70194aa65a48910d7d191829f0cbe8fbbf03015f"
            a=generation(repo,tmp/"slot-a",state,out/"generation-a",initial,(0,1),0)
            b=generation(repo,tmp/"slot-b",state,out/"generation-b",initial,(3,5),1)
            assert b["parent"]==a["candidate"] and b["parent_tree"]==a["candidate_tree"]
            assert a["operation_kind"]=="path-text-guard" and b["operation_kind"]=="sequence-consumer"
            with sqlite3.connect(state/"tasks.sqlite") as db:
                task_count=db.execute("SELECT count(*) FROM dev_tasks").fetchone()[0]
                event_count=db.execute("SELECT count(*) FROM dev_events").fetchone()[0]
            assert task_count==3 and event_count==15
            chain=dict(format="naroth-w2-consecutive-public-fixture-v1",generations=[a,b],ledger_tasks=task_count,ledger_events=event_count,signature_verified=False,semantic_verified=False,production_authorized=False)
            (out/"chain.json").write_text(json.dumps(chain,sort_keys=True,indent=2)+"\n")
            print("W2_CHAIN "+json.dumps(dict(a=a["candidate"],b=b["candidate"],parent_link=True,ledger_tasks=task_count,ledger_events=event_count,signature_verified=False)),flush=True)
        finally:
            git(ROOT,"worktree","remove","--force",str(repo))
    assert identity(ROOT)==initial
if __name__=="__main__":main()
