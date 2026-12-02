"""Actual installed-source worker against an independently frozen natural fault.

No target patch is supplied. Exact W3 public JSON and source-blob provenance
are checked before the worker starts. Unsigned disposable fixture only.
"""
import difflib,hashlib,json,os,shutil,subprocess,sys,tempfile,unittest
from pathlib import Path
import continuance_discovery110 as d,genesis_cogs105 as g

ROOT=Path(__file__).resolve().parent
W3="18a4288784fd484f7a8331ec71a8f8d4e267fadd"
PUBLIC="continuance/public-revision-provenance111.json"
PROVENANCE="continuance/revision-provenance-source111.json"
BLOBS={PUBLIC:"7710be5104531eab74dabf37201949d6b2891e40",PROVENANCE:"c051ff6efa085d6026afe3746b2e4f7fe0650a3d"}
FILES=["continuance_discovery110.py","continuance_worker108.py","continuance_probe108.py",
       "genesis_cogs105.py","genesis_edits105.py","autogenesis_ledger104.py","project_structure.py",
       "self_develop96.py","seth_code91.py","topics.py","waypoints.py","task_memory.py","settings.py",PUBLIC]
def sha(b):return hashlib.sha256(b).hexdigest()
def git(root,*args,data=None):
    return subprocess.check_output(["git","-C",str(root),*args],input=data,timeout=30)
def oid(root,name="HEAD"):return git(root,"rev-parse",name).decode().strip()
def commit(root,msg):
    git(root,"-c","user.name=Naroth W2 disposable fixture","-c","user.email=fixture@invalid","commit","--no-gpg-sign","-m",msg)

class IdentityPrimitives(unittest.TestCase):
    def test_role_bound_streaming_guard_and_shadow_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            consumer="SCHEMA='CREATE TABLE x(id INTEGER PRIMARY KEY)'\ndef lookup(db, value):\n    return db.execute('SELECT body FROM x WHERE id=?',(value,)).fetchone()\n"
            caller="import waypoints as store\ndef collect(db, values):\n    out=[]\n    for key in sorted(set(values)):\n        row=store.lookup(db,key)\n        out.append(row)\n    return out\n"
            for p,s in (("waypoints.py",consumer),("task_memory.py",caller)):(root/p).write_text(s)
            c=g.contract("identity roles",{p:sha((root/p).read_bytes()) for p in ("waypoints.py","task_memory.py")},
                         ["waypoints.py","lookup"],["positive integer IDs"],[dict(module="waypoints",api="lookup",args=[],expected=None)],"a"*40,8)
            catalog=d.identity_catalog(root,c);self.assertEqual(catalog,{("waypoints.py","lookup"):(1,)})
            f,m,l=next(d.lexical_roots(consumer,"waypoints.py"))
            a=d.identity_guards("waypoints.py",consumer,f,m,l,catalog)
            self.assertEqual([x["kind"] for x in a],["identity-scalar-guard"])
            f,m,l=next(d.lexical_roots(caller,"task_memory.py"))
            b=d.identity_guards("task_memory.py",caller,f,m,l,catalog)
            self.assertEqual([x["kind"] for x in b],["identity-collection-guard"])
            changed=d.construct(root,c,c["scope"],[b[0]],a+b)["task_memory.py"]
            # Execute a synthetic trusted fixture only, with a test consumer.
            import types
            ns={};stub=types.SimpleNamespace(lookup=lambda db,value:value)
            exec(changed.replace("import waypoints as store",""),ns);ns["store"]=stub
            self.assertEqual(ns["collect"](None,iter([2,1,1])),[1,2])
            with self.assertRaises(ValueError):ns["collect"](None,iter([1,True]))
            shadow=caller.replace("def collect(db, values):","def collect(db, values, store):")
            f,m,l=next(d.lexical_roots(shadow,"task_memory.py"))
            self.assertEqual(d.identity_guards("task_memory.py",shadow,f,m,l,catalog),[])

def hosted():
    out=ROOT/"w2-evidence"/"natural-provenance";out.mkdir(parents=True)
    initial=oid(ROOT);initial_tree=oid(ROOT,"HEAD^{tree}")
    raw={p:git(ROOT,"show",W3+":"+p) for p in BLOBS}
    for p,blob in BLOBS.items():assert git(ROOT,"hash-object","--stdin",data=raw[p]).decode().strip()==blob
    provenance=json.loads(raw[PROVENANCE]);spec=json.loads(raw[PUBLIC])
    assert provenance["contract"]==PUBLIC and provenance["baseline_commit"]=="806aecb0bc884278623c3ed2e0b28871fbfba940"
    assert type(spec["public"][0]["args"][0]["steps"][2]["args"][1]) is float
    for p,h in provenance["source_blobs"].items():
        assert oid(ROOT,"HEAD:"+p)==h and oid(ROOT,provenance["baseline_commit"]+":"+p)==h
    with tempfile.TemporaryDirectory(prefix="naroth-provenance-runtime-") as tmp:
        tmp=Path(tmp);repo=tmp/"fixture";slot=tmp/"slot";state=tmp/"state";slot.mkdir();state.mkdir()
        git(ROOT,"worktree","add","--detach",str(repo),initial)
        try:
            dest=repo/PUBLIC;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw[PUBLIC])
            git(repo,"add","--",PUBLIC);commit(repo,"Disposable fixture: exact independent public revision identity contract")
            parent=oid(repo);tree=oid(repo,"HEAD^{tree}");assert oid(repo,"HEAD^")==initial
            files={}
            for p in FILES:
                data=git(repo,"show","HEAD:"+p);dest=slot/p;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
                files[p]={"sha256":sha(data),"size":len(data)}
            manifest={"commit":parent,"tree":tree,"files":files}
            (slot/"manifest.json").write_text(json.dumps(manifest,sort_keys=True))
            image=os.environ["NAROTH_W2_IMAGE"];plan_path=out/"plan.json"
            subprocess.run([sys.executable,"-B",str(slot/"continuance_worker108.py"),"--state",str(state),"--out",str(plan_path),"--image",image],check=True,timeout=100,cwd=slot)
            data=plan_path.read_bytes();plan=json.loads(data);ev=plan["events"];tested=ev["tested"];baseline=ev["reproduced"]["baseline"]
            assert plan["source"]==parent and plan["tree"]==tree and plan["phase"]=="awaiting_review" and not plan["production_authorized"]
            assert baseline["mask"]==[False,False,True,True],baseline
            selected=tested["selected"];assert selected and selected["scope"]==sorted(spec["scope"]),tested
            final=tested["attempts"][-1];assert final["observation"]["mask"]==[True]*4 and final["status"]=="public-pass"
            partial=selected["partial_witnesses"];assert partial==final["partials"] and partial["individually_failed"] and partial["complementary"]
            by_id={a["operations"][0]:a for a in tested["attempts"] if len(a["operations"])==1}
            masks=[]
            for h in partial["halves"]:
                a=by_id[h["operation"]];assert g.digest(a)==h["attempt_sha256"] and a["status"]=="rejected"
                assert a["observation"]["passed"]==3 and a["observation"]["mask"][2:]==[True,True]
                masks.append(a["observation"]["mask"])
            assert sorted(masks)==sorted([[False,True,True,True],[True,False,True,True]])
            assert all(sha((slot/p).read_bytes())==h["sha256"] for p,h in files.items())
            patch=[]
            for p,s in selected["changes"].items():
                before=git(repo,"show","HEAD:"+p)
                assert sha(before)==selected["preimages"][p] and sha(s.encode())==selected["postimages"][p]
                patch.extend(difflib.unified_diff(before.decode().splitlines(True),s.splitlines(True),fromfile="a/"+p,tofile="b/"+p))
                (repo/p).write_bytes(s.encode())
            patch_bytes="".join(patch).encode();(out/"candidate.patch").write_bytes(patch_bytes)
            git(repo,"add","--",*selected["scope"]);commit(repo,"Disposable worker-originated natural identity transaction")
            candidate=oid(repo);candidate_tree=oid(repo,"HEAD^{tree}")
            assert oid(repo,"HEAD^")==parent and git(repo,"diff","--name-only",parent,candidate).decode().splitlines()==selected["scope"]
            assert not git(repo,"diff","--summary",parent,candidate)
            git(repo,"bundle","create",str(out/"candidate.bundle"),"HEAD","^"+initial)
            git(ROOT,"bundle","verify",str(out/"candidate.bundle"))
            shutil.copyfile(slot/"manifest.json",out/"manifest.json")
            (out/"public.json").write_bytes(raw[PUBLIC]);(out/"provenance.json").write_bytes(raw[PROVENANCE])
            receipt=dict(format="naroth-w2-natural-transaction-v1",worker_source=initial,worker_tree=initial_tree,parent=parent,parent_tree=tree,
                         candidate=candidate,candidate_tree=candidate_tree,contract_commit=W3,contract_blob=BLOBS[PUBLIC],
                         contract_sha256=sha(raw[PUBLIC]),provenance_sha256=sha(raw[PROVENANCE]),source_blobs=provenance["source_blobs"],
                         baseline=2,total=4,partials=[3,3],joint=4,partial_masks=masks,partial_witnesses=partial,attempts=len(tested["attempts"]),
                         plan_sha256=sha(data),patch_sha256=sha(patch_bytes),bundle_sha256=sha((out/"candidate.bundle").read_bytes()),
                         manifest_sha256=sha((out/"manifest.json").read_bytes()),scope=selected["preimages"],postimages=selected["postimages"],
                         kinds=[o["kind"] for o in selected["operations"]],worker_pid=plan["pid"],task=plan["task"],seconds=plan["elapsed"],
                         image=image,fixture_only=True,semantic_verified=False,signature_verified=False,production_authorized=False)
            (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
            print("W2_NATURAL_TRANSACTION "+json.dumps(receipt,sort_keys=True),flush=True)
        finally:git(ROOT,"worktree","remove","--force",str(repo))
    assert oid(ROOT)==initial and oid(ROOT,"HEAD^{tree}")==initial_tree

if __name__=="__main__":hosted()
