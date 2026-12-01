"""Hosted disposable manifest-bound worker witness. No signer or activation.

The public diagnostic and probe are exact Worker 3 blobs, committed locally into
a fixture parent. The original checkout, repository refs and owner state are
never changed. Candidate bytes originate from the worker's ledger result.
"""
import difflib,hashlib,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
W3="a649943cf30d6f0338fa465f41345d4f0e5e56d3"
PUBLIC={"continuance/public-diagnostic110.json":"6b400b571d4a1bfd7e8898917c7e81de5be13ad2",
        "continuance_public110.py":"0ce77556cb2e927b87de23837b83962f779cd25a"}
FILES=["continuance_discovery110.py","continuance_worker108.py","continuance_probe108.py","genesis_cogs105.py","genesis_edits105.py","autogenesis_ledger104.py","project_structure.py","self_develop96.py","seth_code91.py","topics.py","waypoints.py","settings.py",*PUBLIC]
def sha(data):return hashlib.sha256(data).hexdigest()
def git(root,*args,data=None):
    return subprocess.check_output(["git","-C",str(root),*args],input=data,timeout=30)
def identity(root):
    return tuple(git(root,"rev-parse",x).decode().strip() for x in ("HEAD","HEAD^{tree}"))
def commit(root,msg):
    git(root,"-c","user.name=Naroth W2 disposable fixture","-c","user.email=fixture@invalid","commit","--no-gpg-sign","-m",msg)
def main():
    out=ROOT/"w2-evidence";out.mkdir(exist_ok=True)
    initial=identity(ROOT)
    with tempfile.TemporaryDirectory(prefix="naroth-w2-runtime-") as tmp:
        tmp=Path(tmp);repo=tmp/"fixture";slot=tmp/"slot";state=tmp/"state";slot.mkdir();state.mkdir()
        git(ROOT,"worktree","add","--detach",str(repo),initial[0])
        try:
            for p,blob in PUBLIC.items():
                raw=git(ROOT,"show",W3+":"+p)
                assert git(ROOT,"hash-object","--stdin",data=raw).decode().strip()==blob
                dest=repo/p;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
            git(repo,"add","--",*PUBLIC);commit(repo,"Disposable fixture: exact frozen public diagnostic")
            parent,tree=identity(repo)
            assert git(repo,"rev-parse","HEAD^").decode().strip()==initial[0]
            assert git(repo,"rev-parse","HEAD:waypoints.py").decode().strip()=="70194aa65a48910d7d191829f0cbe8fbbf03015f"
            files={}
            for p in FILES:
                raw=git(repo,"show","HEAD:"+p);dest=slot/p;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
                files[p]={"sha256":sha(raw),"size":len(raw)}
            manifest={"commit":parent,"tree":tree,"files":files}
            (slot/"manifest.json").write_text(json.dumps(manifest,sort_keys=True))
            plan_path=out/"plan.json"
            image=os.environ["NAROTH_W2_IMAGE"]
            subprocess.run([sys.executable,"-B",str(slot/"continuance_worker108.py"),"--state",str(state),"--out",str(plan_path),"--image",image],check=True,timeout=100,cwd=slot)
            raw=plan_path.read_bytes();plan=json.loads(raw);tested=plan["events"]["tested"];baseline=plan["events"]["reproduced"]["baseline"]
            assert plan["source"]==parent and plan["tree"]==tree and plan["phase"]=="awaiting_review" and plan["production_authorized"] is False
            assert baseline["passed"]==0 and baseline["total"]==1
            selected=tested["selected"];assert selected and selected["scope"]==["waypoints.py"]
            assert tested["attempts"][-1]["observation"]["passed"]==1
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
            # Export exact candidate plus its fixture parent; W2 head is prerequisite.
            git(repo,"bundle","create",str(out/"candidate.bundle"),"HEAD","^"+initial[0])
            git(ROOT,"bundle","verify",str(out/"candidate.bundle"))
            receipt=dict(format="naroth-w2-public-runtime-witness-v1",worker_source=initial[0],worker_tree=initial[1],parent=parent,parent_tree=tree,candidate=candidate,candidate_tree=candidate_tree,public_probe_commit=W3,public_blobs=PUBLIC,plan_sha256=sha(raw),patch_sha256=sha(patch_bytes),bundle_sha256=sha((out/"candidate.bundle").read_bytes()),manifest_sha256=sha((slot/"manifest.json").read_bytes()),scope=selected["preimages"],baseline=baseline["passed"],after=tested["attempts"][-1]["observation"]["passed"],total=1,attempts=len(tested["attempts"]),worker_pid=plan["pid"],elapsed=plan["elapsed"],image=image,fixture_only=True,signature_verified=False,semantic_verified=False,production_authorized=False)
            (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
            shutil.copyfile(slot/"manifest.json",out/"manifest.json")
            print("W2_RUNTIME_WITNESS "+json.dumps(receipt,sort_keys=True),flush=True)
        finally:
            git(ROOT,"worktree","remove","--force",str(repo))
    assert identity(ROOT)==initial
if __name__=="__main__":main()
