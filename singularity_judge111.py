"""External immutable-envelope judge for the actual post-activation repair.

The envelope SHA256 must be pinned by the independent caller, not the worker.
The repository must be a disposable trusted checkout containing the exact
activated parent. No candidate code is executed on the host, no signing keys
are accepted, and no activation is performed. Reuses frozen Synchrony cohorts.
"""
import argparse, json, re, shutil, tempfile, time
from pathlib import Path
from continuance_judge109 import Refused, blob, git, oid, require, safe_path, sha, verify_candidate
from continuance_package110 import package_source, verify_package
from perpetuity import verify as v
import continuance_replay110 as r

FORMAT="naroth-immutable-review-envelope-v1"
PLAN_FORMAT="continuance-plan-v1"
MEMBERS={"freeze.json","identity.json","package.json","candidate.patch",
         "candidate.bundle","plan.json","manifest.json","bundle.zip",
         "parent-manifest.json","parent-bundle.zip","parent.sig","release.pub",
         "activation.json"}
PACKAGE=r.PACKAGE|{"continuance/public-discovery110.json":"continuance/public-discovery110.json"}
POLICY_SCOPE={"waypoints.py"}
LIMITS={"candidate.bundle":v.MAX,"bundle.zip":v.MAX,"parent-bundle.zip":v.MAX,
        "candidate.patch":2*1024*1024,"plan.json":2*1024*1024,"parent.sig":64,"release.pub":8192}

def canonical(raw):
    q=v.parse(raw)
    require(v.canon(q)==raw,"noncanonical review document")
    return q

def packet(folder,envelope_raw,expected_digest):
    require(sha(envelope_raw)==oid(expected_digest,64),"envelope digest")
    e=canonical(envelope_raw)
    require(type(e) is dict and set(e)=={"format","family","files","fixture_only","production_authorized"} and
            e["format"]==FORMAT and e["family"]=="lexical-b" and
            e["fixture_only"] is True and e["production_authorized"] is False,"review envelope policy")
    require(type(e["files"]) is dict and set(e["files"])==MEMBERS and
            folder.is_dir() and not folder.is_symlink() and {x.name for x in folder.iterdir()}==MEMBERS,"exact review inventory")
    raw={}
    for name in sorted(MEMBERS):
        data=v.read(folder/name,LIMITS.get(name,262144))
        require(sha(data)==oid(e["files"][name],64),"artifact digest "+name)
        raw[name]=data
    return raw

def validate_plan(repo,freeze,raw,allowed_scope):
    """Generic multi-file exact byte-span reconstruction, no candidate execution."""
    require(type(allowed_scope) in (set,frozenset) and 0<len(allowed_scope)<=16,"trusted allowed scope")
    p=canonical(raw)
    require(p["format"]==PLAN_FORMAT and p["source"]==freeze["parent"] and
            p["tree"]==freeze["parent_tree"] and p["phase"]=="awaiting_review" and
            p["production_authorized"] is False,"plan origin")
    require(sha(raw)==freeze["plan_sha256"] and
            set(p["events"])=={"reproduced","planned","proposed","tested","awaiting_review"},"plan digest/stages")
    s=p["events"]["tested"]["selected"]
    require(type(s) is dict and s["production_authorized"] is False and
            type(s["scope"]) is list and len(s["scope"])==len(set(s["scope"])) and
            set(s["scope"])==set(freeze["scope"])<=allowed_scope and s["scope"],"permitted write set")
    require(set(s["changes"])==set(s["preimages"])==set(s["postimages"])==set(s["scope"]) and
            s["preimages"]==freeze["scope"],"selected scope and preimages")
    ops=s["operations"];proposed=p["events"]["proposed"]["operations"]
    require(type(ops) is list and 1<=len(ops)<=4 and type(proposed) is list and len(proposed)<=128,"operation budget")
    grouped={}
    for o in ops:
        require(type(o) is dict and o in proposed and o["path"] in s["scope"] and
                o["id"]==r.canon_digest({k:z for k,z in o.items() if k!="id"}),"exact operation identity")
        grouped.setdefault(o["path"],[]).append(o)
    require(set(grouped)==set(s["scope"]),"operation/write-set equality")
    for path,items in grouped.items():
        safe_path(path)
        before=blob(repo,freeze["parent"],path);data=before;end=len(before)
        require(sha(before)==oid(s["preimages"][path],64),"source preimage")
        for o in sorted(items,key=lambda x:x["start"],reverse=True):
            a,b=o["start"],o["end"]
            require(type(a) is int and type(b) is int and 0<=a<b<=end and
                    o["source_sha256"]==sha(before) and before[a:b]==o["preimage"].encode("utf-8"),"stale or overlapping span")
            data=data[:a]+o["replacement"].encode("utf-8")+data[b:];end=a
        require(0<len(data)<=v.MAX_FILE and before!=data and data==s["changes"][path].encode("utf-8") and
                sha(data)==oid(s["postimages"][path],64) and data==blob(repo,freeze["candidate"],path),"candidate postimage")
        compile(data,path,"exec",dont_inherit=True)
    return p,s

def activation_binding(a,p,m,parent_manifest,freeze):
    """Bind actual W1 witness bytes; this alone is not a cryptographic attestation
    of process origin. The caller must pin the trusted activation artifact."""
    require(a["format"]=="naroth-synchrony-activation-v1" and a["fixture_only"] is True and
            a["production_authorized"] is False and a["owner_activated"] is False and
            a["retained_state"] is True and a["candidate"]==freeze["parent"]==m["commit"] and
            a["next_plan_sha256"]==freeze["plan_sha256"] and a["next_task"]==p["task"],"activation provenance")
    active=a["activated"];nxt=a["next"];slot=v.slotname(m,parent_manifest)
    require(active["phase"]=="healthy" and active["active"]==slot and
            active["process"]["ready"] is True and active["process"]["model_sha256"]==r.MODEL and
            nxt["phase"]=="candidate_ready" and nxt["source"]==freeze["parent"] and
            p["slot"]==slot and p["manifest_sha256"]==sha(parent_manifest) and
            p["worker_sha256"]==m["files"]["continuance_worker108.py"]["sha256"],"activated worker binding")
    require(type(p.get("prior_tasks")) is list and len(p["prior_tasks"])>0,"retained previous investigation")
    require(nxt["candidate"]==freeze["plan_sha256"] and nxt["task"]==p["task"] and
            nxt["slot"]==slot and nxt["worker_pid"]==p["pid"] and
            a["first"]["task"]!=p["task"] and active["health_verified"] is True and
            active["process"]["slot"]==slot,"exact runtime task and process evidence")

def review(repo,folder,envelope_raw,expected_digest,image):
    start=time.monotonic()
    raw=packet(folder,envelope_raw,expected_digest)
    f=canonical(raw["freeze.json"]);a=canonical(raw["activation.json"])
    require(type(f) is dict and set(f)=={"parent","parent_tree","candidate","candidate_tree","scope","patch_sha256","plan_sha256"},"freeze schema")
    for key in ("parent","parent_tree","candidate","candidate_tree"):oid(f[key])
    require(set(f["scope"])==POLICY_SCOPE,"frozen family scope")
    require(r.oid(repo,f["parent"]+"^{tree}")==f["parent_tree"],"exact parent already present")
    # Import only the exact pinned bundle; its ref name is not authority.
    # Copy pinned bytes to a private directory, avoiding TOCTOU at fetch.
    with tempfile.TemporaryDirectory(prefix="naroth-review-bundle-") as tmp:
        bundle=Path(tmp)/"candidate.bundle";bundle.write_bytes(raw["candidate.bundle"])
        git(repo,"bundle","verify",str(bundle))
        heads=git(repo,"bundle","list-heads",str(bundle)).decode().splitlines()
        require(len(heads)==1,"one frozen bundle head")
        commit,ref=heads[0].split(" ",1)
        require(commit==f["candidate"] and (ref=="HEAD" or re.fullmatch(r"refs/heads/[A-Za-z0-9_/-]+",ref)),"frozen bundle ref")
        git(repo,"fetch","--no-tags","--",str(bundle),ref)
        require(r.oid(repo,"FETCH_HEAD")==commit,"frozen fetched head")
    ident=verify_candidate(repo,f,raw["candidate.patch"],raw["plan.json"])
    require(ident==canonical(raw["identity.json"]),"identity receipt equality")
    p,s=validate_plan(repo,f,raw["plan.json"],POLICY_SCOPE)
    pm=canonical(raw["parent-manifest.json"]);cm=canonical(raw["manifest.json"])
    with tempfile.TemporaryDirectory() as t:
        key=Path(t)/"release.pub";key.write_bytes(raw["release.pub"])
        # Historical signature verification only, not authorization to activate.
        v.verify(raw["parent-manifest.json"],raw["parent.sig"],key,now=pm["not_before"])
    activation_binding(a,p,pm,raw["parent-manifest.json"],f)
    signing=a["signing_receipt"]
    require(signing["commit"]==pm["commit"] and signing["tree"]==pm["tree"] and signing["sequence"]==pm["sequence"] and
            signing["manifest_sha256"]==sha(raw["parent-manifest.json"]) and signing["bundle_sha256"]==sha(raw["parent-bundle.zip"]) and
            signing["signature_sha256"]==sha(raw["parent.sig"]) and signing["release_key_sha256"]==sha(raw["release.pub"]) and
            signing["fixture_only"] is True and signing["production_authorized"] is False,"exact prior signing receipt")
    require(pm["sequence"]==402 and cm["sequence"]==403 and cm["state_schema"]==pm["state_schema"] and cm["model"]==pm["model"],"successor sequence and model/state")
    lock=v.canon(dict(python_abi=__import__("sys").implementation.cache_tag,torch="2.6.0+cpu"))
    generated={"dependency-lock.json":lock}
    def build(rev,seq,epoch):
        files={n:package_source(repo,f["parent"],rev,path) for n,path in PACKAGE.items()}|generated
        return r.build.build(files,seq,rev,r.oid(repo,rev+"^{tree}"),epoch)
    require(build(f["parent"],402,pm["not_before"])==(raw["parent-manifest.json"],raw["parent-bundle.zip"]),"exact activated parent package")
    package=verify_package(repo,ident,raw["manifest.json"],raw["bundle.zip"],PACKAGE,generated,cm["not_before"])
    require(package==canonical(raw["package.json"]) and build(f["candidate"],403,cm["not_before"])==(raw["manifest.json"],raw["bundle.zip"]),"exact successor package")
    neg=0
    for change,patch,plan in [({"patch_sha256":"0"*64},raw["candidate.patch"],raw["plan.json"]),
                              ({"candidate_tree":"0"*40},raw["candidate.patch"],raw["plan.json"]),
                              ({"scope":{"waypoints.py":"0"*64}},raw["candidate.patch"],raw["plan.json"]),
                              ({},raw["candidate.patch"]+b"x",raw["plan.json"]),
                              ({},raw["candidate.patch"],raw["plan.json"]+b" ")]:
        try:verify_candidate(repo,dict(f,**change),patch,plan)
        except Refused:neg+=1
        else:raise Refused("negative accepted")
    # Frozen W3 public and independent cohorts: no reranking on hidden results.
    with tempfile.TemporaryDirectory() as t:
        probe=Path(t);probe.chmod(0o755)
        shutil.copyfile(r.ROOT/"continuance_independent110.py",probe/"probe.py")
        for name,path in (("continuance_public110.py","continuance_public110.py"),("public-discovery110.json","continuance/public-discovery110.json")):
            require(r.oid(repo,r.W3+":"+path)==r.PUBLIC[path],"public source identity")
            (probe/name).write_bytes(blob(repo,r.W3,path))
        before=r.independent(repo,f["parent"],probe,image);after=r.independent(repo,f["candidate"],probe,image)
    require(all(before["public_a"]+before["independent_a"]+after["public_a"]+after["independent_a"]),"A must remain repaired")
    behavior=r.acceptance(before,after,"b")
    full=r.regress(repo,f["candidate"],image)
    evidence=dict(format="naroth-independent-evidence-v1",parent=f["parent"],parent_tree=f["parent_tree"],
        candidate=f["candidate"],candidate_tree=f["candidate_tree"],scope=sorted(POLICY_SCOPE),
        patch_sha256=f["patch_sha256"],plan_sha256=f["plan_sha256"],manifest_sha256=sha(raw["manifest.json"]),
        bundle_sha256=sha(raw["bundle.zip"]),git_bundle_sha256=sha(raw["candidate.bundle"]),
        model_sha256=r.MODEL,dependencies_sha256=sha(lock),sequence=403,structural_verified=True,
        semantic_verified=True,production_authorized=False,negative_controls={"passed":neg,"total":5},
        **behavior,**full,package=package,activation_sha256=sha(raw["activation.json"]),
        envelope_sha256=expected_digest,image=image,seconds=round(time.monotonic()-start,6),
        limits=["Pinned external activation witness is trusted evidence, not hostile-process attestation.",
                "Independent post-freeze cases are not secret holdout.",
                "Fixture review only, no release signature, production approval, or activation of B."])
    return evidence,dict(baseline=before,candidate=after),lock

def main():
    p=argparse.ArgumentParser()
    for k in ("repo","artifact","envelope","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--envelope-sha256",required=True);p.add_argument("--image",required=True);a=p.parse_args()
    evidence,obs,lock=review(a.repo,a.artifact,v.read(a.envelope,262144),a.envelope_sha256,a.image)
    a.out.mkdir()
    v.record(a.out/"evidence.json",evidence);v.record(a.out/"observations.json",obs)
    (a.out/"dependency-lock.json").write_bytes(lock)
    print("SINGULARITY_JUDGE "+json.dumps(evidence,sort_keys=True),flush=True)
if __name__=="__main__":main()
