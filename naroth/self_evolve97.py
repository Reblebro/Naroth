#!/usr/bin/env python3
"""Persistent, bounded evidence-driven experimental development; no deployment.
Reuses v96 isolation, Git snapshots, promotion journal and Waypoint storage.
Default proposal engine is deterministic AST mutation search, not neural inference.
An explicitly configured loopback Ollama backend is optional and never downloaded.
"""
import argparse,ast,collections,dataclasses,difflib,fcntl,json,os,re,shutil,subprocess,sys,tempfile,time,uuid
from pathlib import Path
import self_develop96 as d
import selfdev_evidence97 as evidence
import seth_code91 as code
import selfdev_policy97 as policy
import selfdev_resource97 as resource_contract
import selfdev_finder101 as finder
import selfdev_repair101 as repair
import topics

ROOT=Path(__file__).resolve().parent
VERSION="selfdev-v2-review-only"
HARNESS=ROOT/"selfdev_harness97.py"
BEHAVIOR=ROOT/"selfdev_behavior97.py"
DISCOVERY=ROOT/"selfdev_discovery97.py"
RESOURCE=ROOT/"selfdev_resource97.py"
MAX_ATTEMPTS=2
MAX_HISTORY=200
MAX_PATCH=32*1024
MAX_CANDIDATES=6
MAX_STATE=128*1024*1024

def source_file(root,path):
    if path not in policy.VIEW:raise ValueError("source outside diagnostic policy")
    p=code.safe_path(d.source_dir(root),path)
    raw,text=code.read_text(p);return raw,text

def trusted_digests():
    return {f.name:d.digest(f.read_bytes()) for f in (HARNESS,BEHAVIOR,DISCOVERY,RESOURCE,Path(policy.__file__),Path(__file__),Path(d.__file__),Path(finder.__file__),Path(repair.__file__),ROOT/"seth_code91.py",*(ROOT/n for n in policy.REGRESSION_MODULES))}

def valid_observation(v):
    return (v is None or (type(v) is str and len(v)<=128) or
            (type(v) is dict and len(v)<=8 and all(type(k) is str and len(k)<=64 and type(n) is int and 0<=n<=2**63-1 for k,n in v.items())))

def verify_observations(transport,rows):
    # No expected values or pass/fail criteria enter the observation container.
    r=dict(transport);receipt=r.get("receipt");observed=receipt.get("observed") if isinstance(receipt,dict) else None
    lines=r.get("output","").splitlines()
    if (r.get("status")!="passed" or type(receipt) is not dict or set(receipt)!={"suite","tests","passed","observed"}
        or len(lines)!=1 or not lines[0].startswith("SETH_CHECKS ") or type(observed) is not list
        or len(observed)!=len(rows) or any(not valid_observation(v) for v in observed)):
        r["status"]="unavailable" if r.get("status") not in ("timeout","budget_exhausted","refused") else r["status"]
        return r
    try:
        if json.loads(lines[0][12:])!=receipt:raise ValueError("receipt mismatch")
    except (ValueError,TypeError):r["status"]="unavailable";return r
    failures=[dict(index=i,actual=v,expected=row[-1]) for i,(v,row) in enumerate(zip(observed,rows)) if type(v) is not type(row[-1]) or v!=row[-1]]
    r.update(status="failed" if failures else "passed",checked_cases=len(rows),failed_cases=len(failures),
        output=d.canonical(dict(observed=observed,failures=failures)),verification="host-comparison-v1")
    return r

def run_probe(root,image,probe=None,hidden=False,deadline=None,local_runner=False,isolation=None):
    local=d.resolve_local_runner(local_runner,isolation)
    if deadline is not None and time.monotonic()>=deadline:
        return dict(status="budget_exhausted",probe=probe.id if probe else "existing-regression",partition="heldout" if hidden else "public",**d.isolation_fields(local))
    # Only explicitly selected modules are visible to candidate execution.
    # Neither Git history, controller, nor nonselected tests are mounted.
    with tempfile.TemporaryDirectory(prefix="seth-probe97-") as tmp:
        tmp=Path(tmp);view=tmp/"view";checks=tmp/"checks";view.mkdir();checks.mkdir()
        for name in policy.VIEW:
            raw,_=source_file(root,name);(view/name).write_bytes(raw)
        shutil.copyfile(HARNESS if probe is None else BEHAVIOR,checks/"probe.py")
        if probe is None:
            for name in policy.REGRESSION_MODULES:
                source=ROOT/name;dest=checks/name
                dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(source,dest)
            for parent in sorted({Path(name).parent for name in policy.REGRESSION_MODULES if Path(name).parent!=Path(".")}):
                init=ROOT/parent/"__init__.py"
                dest=checks/parent/"__init__.py"
                if init.is_file() and not init.is_symlink():dest.write_bytes(init.read_bytes())
            modules=[dict(name=policy.module_name(name),exclude=list(policy.regression_exclusions(name)))
                     for name in policy.REGRESSION_MODULES]
            config=dict(regression=True,rows=[],modules=modules)
        else:
            rows=probe.hidden if hidden else probe.public
            config=dict(requests=[row[:3] for row in rows])
        d.atomic(checks/"cases.json",config)
        (checks/"cases.json").chmod(0o644)
        budget=lambda:60 if deadline is None else max(1,min(60,int(deadline-time.monotonic())))
        r=d.sandbox(view,checks,"regression",image,timeout=budget(),local_runner=local)
        # Retry infrastructure failures once, never retry a valid failed assertion.
        if probe is not None:r=verify_observations(r,rows)
        if r["status"]=="unavailable" and (deadline is None or time.monotonic()+5<deadline):
            r=d.sandbox(view,checks,"regression",image,timeout=budget(),local_runner=local)
            if probe is not None:r=verify_observations(r,rows)
            r["infrastructure_retry"]=True
        r["probe"]=probe.id if probe else "existing-regression"
        r["partition"]="heldout" if hidden else "public"
        r["harness_sha256"]=d.digest((checks/"probe.py").read_bytes())
        r["cases_sha256"]=d.digest((checks/"cases.json").read_bytes()) if probe is None else d.digest(d.canonical(rows).encode())
        return r

def observe(root,image,deadline=None,local_runner=False,isolation=None):
    local=d.resolve_local_runner(local_runner,isolation)
    out={"regression":run_probe(root,image,deadline=deadline,local_runner=local),"public":{},"heldout":{},"source":{}}
    for p in policy.PROBES:
        raw,text=source_file(root,p.path)
        out["source"][p.path]=d.digest(raw)
        out["public"][p.id]=run_probe(root,image,p,deadline=deadline,local_runner=local)
        out["heldout"][p.id]=run_probe(root,image,p,True,deadline,local_runner=local)
    return out

def all_results(obs):
    return [obs["regression"],*obs["public"].values(),*obs["heldout"].values()]

def history(db):
    if not db.exists():return []
    with topics.dbopen(db) as conn:
        rows=conn.execute("SELECT b.body FROM topics t JOIN topic_knowledge tk ON tk.topic=t.id JOIN knowledge k ON k.id=tk.knowledge JOIN blobs b ON b.digest=k.digest WHERE t.name=? ORDER BY k.id DESC LIMIT ?",(d.TOPIC,MAX_HISTORY)).fetchall()
    return [json.loads(x[0]) for x in rows]

def discover(obs,records):
    findings=[]
    for p in policy.PROBES:
        evidence=obs["public"][p.id]
        hidden=obs["heldout"][p.id]
        if evidence["status"]!="failed":continue
        sha=obs["source"][p.path]
        failures=[r for r in records if r.get("target")==p.id and r.get("source_sha256")==sha and r.get("status") in ("rejected","no_candidate","model_unavailable","interrupted")]
        # Historical receipts inform eligibility, never supply executable instructions.
        last=max([r.get("finished_at",0) for r in failures],default=0)
        priority=p.value*10-p.risk*3-p.cost-15*len(failures)
        findings.append(dict(id=p.id,component=p.path,symbol=p.symbol,observed=evidence["status"],
            evidence_sha256=evidence["cases_sha256"],evidence_output=code.clip(evidence["output"],1400),
            heldout_status=hidden["status"],hypothesis=p.description,benefit=p.benefit,
            dependencies=list(p.dependencies),risk=p.risk,estimated_cost=p.cost,confidence="reproduced",
            verification=["existing regression",p.id+" public",p.id+" heldout","previously passing probes"],
            source_sha256=sha,priority=priority,previous_failed_attempts=len(failures),last_failure=last,
            expected_behavior_source="trusted diagnostic contract",evidence_expires_on_source_or_policy_change=True,
            eligible=len(failures)<MAX_ATTEMPTS))
    return sorted(findings,key=lambda x:(-x["priority"],x["id"]))

def rewrite(text,node,replacement):
    # AST offsets are UTF-8 bytes. Only a single source span is rewritten.
    data=text.encode("utf-8");lines=data.splitlines(keepends=True)
    start=sum(map(len,lines[:node.lineno-1]))+node.col_offset
    end=sum(map(len,lines[:node.end_lineno-1]))+node.end_col_offset
    if not 0<=start<end<=len(data):raise ValueError("source span")
    out=(data[:start]+replacement.encode()+data[end:]).decode("utf-8")
    compile(out,"candidate.py","exec",dont_inherit=True)
    return out

def mutations(text,p):
    """Generate candidate strategies from source AST and public evidence only.
    No full expected patches or hidden fixtures enter this function.
    """
    tree=ast.parse(text);out=[]
    if p.strategy=="regex-boundary":
        for stmt in tree.body:
            if type(stmt) is not ast.Assign or len(stmt.targets)!=1 or type(stmt.targets[0]) is not ast.Name or stmt.targets[0].id!=p.symbol:continue
            call=stmt.value
            if type(call) is not ast.Call or not call.args:continue
            node=call.args[0]
            if type(node) is not ast.Constant or type(node.value) is not str:continue
            original=node.value
            # Explore alternative right-edge assertions. Keep left edge unchanged.
            stem=original[:-2] if original.endswith(r"\b") else original
            for tail in (r"(?!\w)","",r"(?=\s|$)",r"(?=\W|$)",r"\b"):
                revised=stem+tail
                if revised==original:continue
                try:re.compile(revised)
                except re.error:continue
                out.append((tail or "remove-right-boundary",rewrite(text,node,repr(revised))))
    elif p.strategy=="regex-type-suffix":
        # Infer a missing class-name suffix from public counterexamples. Explore
        # strict colon termination and a more general variant; held-out cases
        # never enter the generator.
        suffixes=set()
        for row in p.public:
            if row[-1]!="exception":continue
            name=row[2][1].split(":",1)[0]
            match=re.search(r"[A-Z][a-z]+$",name)
            if match:suffixes.add(match.group())
        for stmt in tree.body:
            if type(stmt) is not ast.Assign or len(stmt.targets)!=1 or type(stmt.targets[0]) is not ast.Name or stmt.targets[0].id!=p.symbol:continue
            if type(stmt.value) is not ast.Call or not stmt.value.args:continue
            node=stmt.value.args[0]
            if type(node) is not ast.Constant or type(node.value) is not str:continue
            original=node.value
            if original.count("Exception")!=1:continue
            for suffix in sorted(suffixes-{"Exception"}):
                if not re.fullmatch(r"[A-Za-z]+",suffix):continue
                for end in ("(?=:)", ""):
                    revised=original.replace("Exception","(?:Exception|"+suffix+end+")",1)
                    re.compile(revised)
                    out.append(("class-suffix:"+suffix+end,rewrite(text,node,repr(revised))))
    elif p.strategy=="unit-guard":
        out.extend(resource_contract.guard_mutations(text,p,rewrite))
    elif p.strategy=="membership-extension":
        # Infer one-token phrase alternatives from positive public diagnostics.
        # Preserve the existing match and propose the observed variant as an OR.
        wanted=[row[2][0].lower() for row in p.public if row[-1]=="missing_file"]
        functions=[n for n in tree.body if type(n) is ast.FunctionDef and n.name==p.symbol]
        ranked=[]
        for fn in functions:
            for node in ast.walk(fn):
                if type(node) is not ast.Compare or len(node.ops)!=1 or type(node.ops[0]) is not ast.In or len(node.comparators)!=1:continue
                if type(node.left) is not ast.Constant or type(node.left.value) is not str or type(node.comparators[0]) is not ast.Name:continue
                original=node.left.value;words=original.split()
                if len(words)<3:continue
                for sample in wanted:
                    tokens=re.findall(r"[a-z]+",sample)
                    for i in range(len(tokens)-len(words)+1):
                        alt=tokens[i:i+len(words)]
                        if sum(a!=b for a,b in zip(words,alt))!=1:continue
                        phrase=" ".join(alt);rhs=node.comparators[0].id
                        revised=f"({original!r} in {rhs} or {phrase!r} in {rhs})"
                        ranked.append((len(phrase),phrase,rewrite(text,node,revised)))
        out.extend((phrase,source) for _,phrase,source in sorted(ranked,key=lambda x:(-x[0],x[1])))
    seen=set()
    for strategy,source in out:
        h=d.digest(source.encode())
        if h not in seen:
            seen.add(h);yield strategy,source

def patch_for(root,p,text):
    raw,old=source_file(root,p.path)
    if old==text:raise ValueError("unchanged candidate")
    # Existing source files use a terminating newline. Reject other formats
    # rather than generating a malformed diff.
    if not old.endswith("\n") or not text.endswith("\n"):raise ValueError("unsupported newline format")
    raw="".join(difflib.unified_diff(old.splitlines(True),text.splitlines(True),fromfile="a/"+d.repo_path(root,p.path),tofile="b/"+d.repo_path(root,p.path))).encode()
    if not 0<len(raw)<=MAX_PATCH:raise ValueError("patch size")
    return raw

def apply(root,p,patch):
    if not d.clean(root) or not 0<len(patch)<=MAX_PATCH:raise ValueError("dirty or oversized candidate")
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"change.patch";path.write_bytes(patch)
        d.git(root,"apply","--check","--",str(path));d.git(root,"apply","--",str(path))
    if d.git(root,"diff","--name-only","HEAD","--").splitlines()!=[d.repo_path(root,p.path)] or p.path not in policy.EDITABLE:raise ValueError("scope violation")
    if d.git(root,"diff","--summary","HEAD","--") or d.git(root,"ls-files","--others","--exclude-standard"):raise ValueError("metadata or untracked changes")
    raw,_=source_file(root,p.path);compile(raw,p.path,"exec",dont_inherit=True)

def apply_finding(root,finding,patch,changed_paths=None):
    rels=list(changed_paths or [finding.get("path")])
    if not rels or len(set(rels))!=len(rels) or len(rels)>2:raise ValueError("discovery scope violation")
    for rel in rels:
        if not isinstance(rel,str) or not finder.path_allowed_for_finding(root,finding,rel):
            raise ValueError("discovery scope violation")
    if not d.clean(root) or not 0<len(patch)<=MAX_PATCH:raise ValueError("dirty or oversized candidate")
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"change.patch";path.write_bytes(patch)
        d.git(root,"apply","--check","--",str(path));d.git(root,"apply","--",str(path))
    expected=[d.repo_path(root,rel) for rel in rels]
    changed=d.git(root,"diff","--name-only","HEAD","--").splitlines()
    if sorted(changed)!=sorted(expected):raise ValueError("discovery scope violation")
    if d.git(root,"diff","--summary","HEAD","--") or d.git(root,"ls-files","--others","--exclude-standard"):raise ValueError("metadata or untracked changes")
    for rel in rels:
        raw=finder._read(finder.source_root(root)/rel)
        if raw is None:raise ValueError("candidate source unreadable")
        compile(raw,rel,"exec",dont_inherit=True)

def _discovery_candidates(root,finding,plan_result=None):
    plan_result=plan_result if plan_result is not None else repair.plan_finding(root,finding)
    if plan_result.get("status")!="planned":return
    for item in plan_result.get("plans") or []:
        changes=item.get("changes") or {}
        if not 1<=len(changes)<=2:continue
        parts=[]
        for rel,revised in changes.items():
            try:parts.append(finder.patch_for(root,rel,revised))
            except (OSError,ValueError,TypeError):parts=[];break
        if not parts:continue
        patch=b"".join(parts)
        if len(patch)>MAX_PATCH:continue
        meta=dict(component=next(iter(changes)),relpaths=list(changes),
                  allowed_files=[d.repo_path(root,rel) for rel in changes])
        yield item.get("strategy") or "repair",patch,meta

def _discovery_eligible(finding,records,backoff):
    sha=finding.get("source_sha256")
    failures=[r for r in records if r.get("target")==finding["target"] and r.get("source_sha256")==sha
              and r.get("status") in ("rejected","no_candidate","model_unavailable","interrupted")]
    last=max([r.get("finished_at",0) for r in failures],default=0)
    return len(failures)<MAX_ATTEMPTS and time.time()-last>=backoff

def compare(before,after,target):
    if any(r["status"] not in ("passed","failed") for r in all_results(before)+all_results(after)):return "infrastructure_unavailable"
    if after["regression"]["status"]!="passed":return "regression"
    for partition in ("public","heldout"):
        if after[partition][target]["status"]!="passed":return "target_unfixed"
        for name,row in before[partition].items():
            if row["status"]=="passed" and after[partition][name]["status"]!="passed":return "regression"
    if before["public"][target]["status"]!="failed":return "no_improvement"
    return "verified_candidate"

class ScopedAgent(code.Workspace):
    def __init__(self,root,p,image,local_runner=False):
        super().__init__(d.source_dir(root),tests=[["trusted","regression"],["trusted",p.id]])
        self.p=p;self.image=image;self.local_runner=local_runner
    def files(self,prefix=""):return [x for x in super().files(prefix) if x in policy.VIEW]
    def dispatch(self,a):
        if not isinstance(a,dict):raise ValueError("object expected")
        t=a.get("tool")
        if t=="read" and a.get("path") not in policy.VIEW:raise ValueError("read scope")
        if t=="replace" and a.get("path")!=self.p.path:raise ValueError("edit scope")
        if t=="create":raise ValueError("no new files")
        if t=="test":
            i=a.get("index")
            if type(i) is not int or i not in (0,1):raise ValueError("test scope")
            r=run_probe(self.root,self.image,self.p if i==1 else None,local_runner=self.local_runner)
            r.update(command=self.tests[i],patch_sha256=code.sha(self.patch()))
            self.events.append(r);return r
        return super().dispatch(a)

def worker(a):
    p=policy.BY_ID[a.target]
    w=ScopedAgent(a.repo.resolve(strict=True),p,a.image,local_runner=getattr(a,"local_runner",False))
    goal="Investigate "+p.path+" "+p.symbol+". Reproduced observation: "+p.description+" Preserve existing behavior. Use tests 0 and 1, inspect diff and finish."
    raw,receipt=code.run_agent(w,goal,code.Ollama(a.model,4096,90),a.rounds)
    if len(raw)>MAX_PATCH:raise ValueError("patch size")
    (a.state/"model.patch").write_bytes(raw);d.atomic(a.state/"model.json",receipt)
    return 0

def candidates(base,p,image,folder,engine,model,seconds,rounds,local_runner=False):
    _,text=source_file(base,p.path)
    if engine=="mutation":
        for strategy,source in list(mutations(text,p))[:MAX_CANDIDATES]:
            yield strategy,patch_for(base,p,source)
    else:
        with tempfile.TemporaryDirectory(prefix="seth-agent97-") as tmp:
            work=Path(tmp)/"work";d.make_clone(base,work)
            cmd=[sys.executable,str(Path(__file__).resolve()),"worker","--repo",str(work),"--state",str(folder),"--target",p.id,"--image",image or d.ISOLATION_LOCAL,"--model",model,"--rounds",str(rounds)]
            if local_runner:cmd.append("--local-runner")
            try:
                proc=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=seconds)
                if proc.returncode==0 and (folder/"model.patch").is_file():
                    patch=(folder/"model.patch").read_bytes()
                    if patch:yield "external-model",patch
            except (OSError,subprocess.SubprocessError):return

def _prepare_candidate(base,work,state,folder,report,patch):
    old=report["baseline"]
    if d.oid(base)!=old or not d.promotion_clean(base):raise ValueError("stale experimental baseline")
    declared=report.get("changed_files")
    if isinstance(declared,list):
        if not 1<=len(declared)<=2 or len(set(declared))!=len(declared) or any(not isinstance(x,str) or not x.endswith(".py") or Path(x).is_absolute() or ".." in Path(x).parts for x in declared):
            raise ValueError("invalid promotion change scope")
        expected=sorted(declared)
        if report.get("component") is not None and d.repo_path(work,report["component"]) not in expected:
            raise ValueError("promotion scope mismatch")
    else:
        expected=[d.repo_path(work,report["component"])]
    if d.oid(work)==old:
        changed=d.git(work,"diff","--name-only","HEAD","--").splitlines()
        if sorted(changed)!=sorted(expected):raise ValueError("promotion scope mismatch")
        if d.git(work,"diff","--summary","HEAD","--") or d.git(work,"ls-files","--others","--exclude-standard"):
            raise ValueError("metadata or untracked candidate")
        d.git(work,"add","--",*expected)
        d.git(work,"-c","user.name=Seth Experiment","-c","user.email=seth@invalid","commit","-m","Verified experiment "+report["id"])
    new=d.oid(work)
    if not re.fullmatch(r"[0-9a-f]{40,64}",new) or d.git(work,"rev-parse",new+"^")!=old or not d.clean(work):
        raise ValueError("invalid candidate commit")
    if sorted(d.git(work,"diff","--name-only",old,new,"--").splitlines())!=sorted(expected):
        raise ValueError("promotion scope mismatch")
    bundle=folder/"candidate.bundle"
    d.git(work,"bundle","create",str(bundle),"HEAD","^"+old)
    d.git(base,"bundle","verify",str(bundle))
    d.git(base,"fetch","--no-tags","--",str(bundle),"HEAD")
    if d.oid(base)!=old or not d.promotion_clean(base):raise ValueError("stale experimental baseline")
    (folder/"changes.patch").write_bytes(patch)
    report.update(candidate_commit=new,candidate_tree=d.git(work,"rev-parse","HEAD^{tree}"),
                  patch_sha256=d.digest(patch),bundle_sha256=d.digest(bundle.read_bytes()),
                  rollback_commit=old)
    return new

def prepare_promotion(base,work,state,folder,report,patch,key_path=None):
    folder=Path(folder)
    if folder.is_symlink() or not folder.is_dir():raise ValueError("invalid promotion folder")
    _prepare_candidate(base,work,state,folder,report,patch)
    return d.prepare_promotion(base,work,state,folder,report,key_path=key_path)

def promote(base,work,state,folder,report,patch,receipt_path=None,key_path=None,require_signed=False,allow_unsigned=False):
    folder=Path(folder)
    d.require_transaction_clean(base)
    receipt=Path(receipt_path) if receipt_path is not None else folder/"review-receipt.json"
    if not receipt.is_file() or receipt.is_symlink():
        raise ValueError("self-development apply refused: review receipt missing")
    old=report["baseline"]
    if d.oid(base)!=old or not d.promotion_clean(base):raise ValueError("stale experimental baseline")
    meta=report.get("promotion_review")
    if not report.get("candidate_commit") or not (folder/"review-bundle.json").is_file() or not isinstance(meta,dict):
        _prepare_candidate(base,work,state,folder,report,patch)
        d.build_promotion_bundle(base,work,folder,report)
    result=d.apply_promotion(base,state,folder,report,receipt_path=receipt,key_path=key_path,
                             require_signed=require_signed,allow_unsigned=allow_unsigned)
    report.update(status="verified_candidate")
    # A review-only handoff, not a release announcement or an installation receipt.
    d.atomic(folder/"integration-review.json",dict(format="seth-integration-review-v1",base=old,candidate=report["candidate_commit"],
        patch_sha256=report["patch_sha256"],bundle_sha256=report["bundle_sha256"],required=["integration branch","full regression and security review","authenticated release","verified staging","authorized activation","health checks and rollback"],authorized=False,installed=False))
    d.atomic(folder/"report.json",report)
    return result

def cycle(base,state,image,engine,model,seconds,rounds,backoff,deadline,key_path=None,require_signed=False,local_runner=False,isolation=None,discovery_target=None):
    local=d.resolve_local_runner(local_runner,isolation)
    ident=uuid.uuid4().hex;folder=state/"runs"/ident;folder.mkdir(parents=True,mode=0o700)
    db=state/"waypoints.sqlite";records=history(db);prev=records[0] if records else None
    head=d.oid(base);report=dict(id=ident,policy=VERSION,baseline=head,previous_experiment=prev.get("id") if prev else None,
        previous_status=prev.get("status") if prev else None,previous_candidate=prev.get("candidate_commit") if prev else None,
        previous_records_consulted=len(records),backend=engine,native_neural_inference=False,production_activated=False,status="error",
        harness_sha256=d.digest(HARNESS.read_bytes()),policy_sha256=d.digest(Path(policy.__file__).read_bytes()),trusted_digests=trusted_digests(),image=image,
        **d.isolation_fields(local))
    d.atomic(state/"active.json",dict(id=ident,baseline=head,started=int(time.time()),backend=engine))
    publish_status(state,report,"observing")
    try:
        before=observe(base,image,deadline,local_runner=local);report["observation"]=before
        if any(x["status"]=="budget_exhausted" for x in all_results(before)):report["status"]="budget_exhausted"
        elif any(x["status"] not in ("passed","failed") for x in all_results(before)):report["status"]="infrastructure_unavailable"
        elif before["regression"]["status"]!="passed":report["status"]="baseline_regression"
        else:
            findings=discover(before,records);report["discoveries"]=findings
            eligible=[r for r in findings if r["eligible"] and time.time()-r["last_failure"]>=backoff]
            chosen_policy=eligible[0] if eligible else None
            if discovery_target:chosen_policy=None
            chosen_finding=None;requested_error=None;planner_refusal=None;plan_result=None
            if chosen_policy is None:
                target_tests=bool(discovery_target and discovery_target.startswith("discovery:test_failure:"))
                target_modules=None
                if target_tests:
                    parts=discovery_target.split(":",3)
                    relpath=parts[2] if len(parts)>2 else ""
                    if relpath.endswith(".py"):
                        target_modules=[relpath[:-3].replace("/",".")]
                dfindings=finder.discover(base,include_probes=True,local_runner=local,
                                           observation=before,include_tests=target_tests,
                                           test_modules=target_modules,limit=128)
                report["deficiency_discoveries"]=[
                    {k:f.get(k) for k in ("id","signal","path","line","message","evidence",
                                          "impact","risk","fingerprint","target","source_sha256",
                                          "capability_before")}
                    for f in dfindings]
                if discovery_target:
                    matches=[f for f in dfindings if f.get("target")==discovery_target]
                    if not matches and discovery_target.startswith("discovery:uncovered_public_function:"):
                        # Discovery collates references by bare symbol name. When another
                        # module has a same-named tested function, an explicitly requested
                        # target can disappear from dfindings even though this module has
                        # no module-scoped test reference yet.
                        parts=discovery_target.split(":",3)
                        if len(parts)==4:
                            rel,symbol=parts[2],parts[3]
                            try:
                                source_file=finder.source_root(base)/rel
                                text=finder._read(source_file)
                                tree=ast.parse(text) if text is not None else None
                            except (OSError,SyntaxError,ValueError):
                                text=None;tree=None
                            node=None
                            if tree is not None:
                                for item in tree.body:
                                    if isinstance(item,(ast.FunctionDef,ast.AsyncFunctionDef)) and item.name==symbol:
                                        node=item;break
                            if node is not None and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",symbol):
                                covered=finder._module_test_reference(base,rel,symbol)
                                if not covered:
                                    msg=f"public function '{symbol}' has no module-scoped reference in any test file"
                                    f=finder._finding("uncovered_public_function",rel,node.lineno,msg,symbol,
                                                      extra=dict(symbol=symbol),root=base)
                                    f["capability_before"]=dict(passed=False,status="failed",
                                                                output=f"{rel}: module-scoped test reference for '{symbol}' missing")
                                    matches=[f];report["deficiency_discoveries"].append(
                                        {k:f.get(k) for k in ("id","signal","path","line","message","evidence",
                                                              "impact","risk","fingerprint","target","source_sha256",
                                                              "capability_before")})
                    if not matches:
                        requested_error="requested discovery target no longer found (already fixed or changed): "+discovery_target
                    else:
                        f=matches[0]
                        if f.get("capability_before",{}).get("passed") is not False:
                            requested_error="requested discovery target capability check does not fail before repair: "+discovery_target
                        elif not _discovery_eligible(f,records,backoff):
                            requested_error="requested discovery target is in backoff or exhausted attempts: "+discovery_target
                        else:chosen_finding=f
                else:
                    for f in dfindings:
                        if f.get("signal")!="unused_import":continue
                        if not finder.repair_allowed(base,f.get("path")):continue
                        if f.get("capability_before",{}).get("passed") is not False:continue
                        if not _discovery_eligible(f,records,backoff):continue
                        chosen_finding=f;break
            if chosen_finding is not None and chosen_policy is None:
                plan_result=repair.plan_finding(base,chosen_finding)
                if plan_result.get("status")!="planned":
                    planner_refusal=plan_result.get("reason") or "repair planner refused"
                    report["planner"]=plan_result
            if requested_error:
                report.update(target=discovery_target,status="planner_refused",reason=requested_error,repair_refusal=requested_error)
            elif planner_refusal:
                report.update(target=chosen_finding["target"],component=chosen_finding["path"],
                              source_sha256=chosen_finding["source_sha256"],status="planner_refused",
                              reason=planner_refusal,repair_refusal=planner_refusal)
            elif chosen_policy is None and chosen_finding is None:
                report["status"]="no_eligible_opportunity" if findings else "no_reproduced_public_defect"
            elif time.monotonic()>=deadline:report["status"]="budget_exhausted"
            else:
                p=policy.BY_ID[chosen_policy["id"]] if chosen_policy is not None else None
                target_id=p.id if p is not None else chosen_finding["target"]
                component=(p.path if p is not None else (plan_result.get("plans") or [{}])[0].get("component") or chosen_finding["path"])
                source_sha=chosen_policy["source_sha256"] if chosen_policy is not None else chosen_finding["source_sha256"]
                hypothesis=chosen_policy["hypothesis"] if chosen_policy is not None else chosen_finding["message"]
                if p is None:
                    report["discovery_finding"]=dict(chosen_finding)
                    report["repair_plans"]=[dict(strategy=x.get("strategy"),summary=x.get("summary"),component=x.get("component")) for x in plan_result.get("plans") or []]
                    report["changed_files"]=[d.repo_path(base,rel) for rel in (plan_result.get("plans") or [{}])[0].get("changes",{})]
                report.update(target=target_id,component=component,source_sha256=source_sha,
                              hypothesis=hypothesis,candidates=[])
                d.atomic(state/"active.json",dict(id=ident,baseline=head,target=target_id,source_sha256=source_sha,started=int(time.time()),backend=engine))
                publish_status(state,report,"proposing")
                with tempfile.TemporaryDirectory(prefix="seth-candidates97-") as tmp:
                    tmp=Path(tmp);accepted=[]
                    if p is not None:
                        iterator=((s,pt,None) for s,pt in candidates(base,p,image,folder,engine,model,max(1,min(seconds,int(deadline-time.monotonic()))),rounds,local_runner=local))
                    else:
                        iterator=_discovery_candidates(base,chosen_finding,plan_result)
                    for i,(strategy,patch,meta) in enumerate(iterator):
                        if i>=MAX_CANDIDATES or time.monotonic()>=deadline:break
                        work=tmp/f"c{i}";d.make_clone(base,work)
                        allowed=meta.get("allowed_files") if meta else [component]
                        attempt=dict(index=i,strategy=strategy,patch_sha256=d.digest(patch),baseline=head,backend=engine,model=model if engine=="ollama" else None,allowed_files=allowed,status="error")
                        if meta:attempt.update(component=meta.get("component"),changed_files=meta.get("allowed_files"))
                        try:
                            publish_status(state,report,"verifying")
                            if p is not None:
                                apply(work,p,patch)
                                public=run_probe(work,image,p,deadline=deadline,local_runner=local);attempt["public"]=public
                                if public["status"]=="passed":
                                    # Evaluate every passing candidate on separate cases and
                                    # all accumulated regressions, then compare verified ones.
                                    after=observe(work,image,deadline,local_runner=local);attempt["evaluation"]=after
                                    attempt["status"]=compare(before,after,p.id)
                                    if attempt["status"]=="verified_candidate":
                                        passes=sum(x["status"]=="passed" for x in all_results(after))
                                        accepted.append(((-passes,len(patch),i),work,patch,attempt))
                                else:attempt["status"]="rejected" if public["status"]=="failed" else "infrastructure_unavailable"
                            else:
                                apply_finding(work,chosen_finding,patch,changed_paths=meta.get("relpaths"))
                                capability=finder.check_finding(work,chosen_finding)
                                attempt["capability_check"]=capability
                                if capability.get("passed"):
                                    after=observe(work,image,deadline,local_runner=local)
                                    attempt["evaluation"]=after
                                    statuses=[x["status"] for x in all_results(after)]
                                    if all(status=="passed" for status in statuses):
                                        attempt["status"]="verified_candidate"
                                        passes=sum(status=="passed" for status in statuses)
                                        accepted.append(((-passes,len(patch),i),work,patch,attempt))
                                    elif any(status=="failed" for status in statuses):attempt["status"]="regression"
                                    else:attempt["status"]="infrastructure_unavailable"
                                else:attempt["status"]="rejected"
                        except (OSError,ValueError,TypeError,SyntaxError,subprocess.SubprocessError) as e:attempt.update(status="error",error=code.clip(str(e),1000))
                        report["candidates"].append(attempt)
                        d.atomic(folder/"progress.json",report)
                    if accepted:
                        _,work,patch,attempt=min(accepted,key=lambda x:x[0])
                        report["selected_candidate"]=attempt["index"];report["evaluation"]=attempt["evaluation"]
                        if p is None:
                            report["component"]=attempt.get("component") or component
                            report["changed_files"]=attempt.get("changed_files") or report.get("changed_files")
                        publish_status(state,report,"experimental_promotion")
                        receipt_path=prepare_promotion(base,work,state,folder,report,patch,key_path=key_path)
                        promote(base,work,state,folder,report,patch,receipt_path=receipt_path,
                                key_path=key_path,require_signed=require_signed)
                    else:
                        if time.monotonic()>=deadline:report["status"]="budget_exhausted"
                        elif any(x["status"]=="infrastructure_unavailable" for x in report["candidates"]):report["status"]="infrastructure_unavailable"
                        else:report["status"]="rejected" if report["candidates"] else "model_unavailable" if engine=="ollama" else "no_candidate"
    except (OSError,ValueError,KeyError,TypeError,SyntaxError,subprocess.SubprocessError) as e:
        report.update(status="error",error=code.clip(str(e),1000))
        if (state/"pending-promotion.json").exists():raise
    report.update(next_baseline=d.oid(base),finished_at=int(time.time()))
    report["waypoint_checkpoint"]=d.archive(db,report)
    try:report["evidence_bundle"]=evidence.write_bundle(state,report,folder,key_path=key_path,require_signed=require_signed)
    except ValueError as exc:report["evidence_error"]=str(exc)
    meta=report.get("evidence_bundle") if isinstance(report.get("evidence_bundle"),dict) else {}
    report["signature_algorithm"]=meta.get("signature_algorithm")
    report["key_id"]=meta.get("key_id")
    d.atomic(folder/"report.json",report);d.atomic(state/"last.json",report)
    (state/"pending-promotion.json").unlink(missing_ok=True);(state/"active.json").unlink(missing_ok=True)
    publish_status(state,report,"awaiting_review" if report["status"]=="verified_candidate" else "completed" if report["status"]=="no_reproduced_public_defect" else "blocked")
    print("CYCLE97",d.canonical({k:report.get(k) for k in ("id","baseline","target","status","next_baseline","previous_experiment","previous_candidate","previous_records_consulted","waypoint_checkpoint","reason","repair_refusal") if report.get(k) is not None}),flush=True)
    return report

def publish_status(state,report,phase):
    # Redacted state only. A phase receipt is an observation, not live liveness.
    bundle=report.get("evidence_bundle") if isinstance(report.get("evidence_bundle"),dict) else {}
    payload=dict(format="seth-development-observation-v2",policy=VERSION,phase=phase,
        status=report.get("status"),target=report.get("target"),backend=report.get("backend"),
        baseline=report.get("baseline"),experimental_head=report.get("next_baseline") or report.get("baseline"),
        last_verified_candidate=report.get("candidate_commit") or report.get("previous_candidate"),
        signature_algorithm=bundle.get("signature_algorithm"),key_id=bundle.get("key_id"),
        waypoint_checkpoint=report.get("waypoint_checkpoint"),observed_at=int(time.time()),active=False,
        isolation=report.get("isolation"),isolation_notice=report.get("isolation_notice"),
        production_activated=False)
    d.atomic(state/"observation.json",payload)

def resume(base,state):
    d.recover(base,state)
    active=state/"active.json"
    if not active.exists():return
    r=d.load(active);last=d.load(state/"last.json") if (state/"last.json").exists() else {}
    if last.get("id")!=r["id"]:
        if not re.fullmatch(r"[0-9a-f]{32}",r["id"]) or r["baseline"]!=d.oid(base):raise ValueError("corrupted active experiment")
        receipt=dict(id=uuid.uuid4().hex,status="interrupted",interrupted_experiment=r["id"],baseline=d.oid(base),
                     target=r.get("target"),source_sha256=r.get("source_sha256"),finished_at=int(time.time()),production_activated=False)
        receipt["waypoint_checkpoint"]=d.archive(state/"waypoints.sqlite",receipt);d.atomic(state/"last.json",receipt)
    active.unlink()

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="cmd",required=True)
    r=sub.add_parser("run");r.add_argument("--repo",type=Path,required=True);r.add_argument("--state",type=Path,required=True)
    r.add_argument("--cycles",type=int,default=4);r.add_argument("--session-seconds",type=int,default=900)
    r.add_argument("--engine",choices=("mutation","ollama"),default="mutation");r.add_argument("--model")
    r.add_argument("--agent-seconds",type=int,default=180);r.add_argument("--rounds",type=int,default=12);r.add_argument("--backoff",type=int,default=300)
    r.add_argument("--rollback-experiment");r.add_argument("--audit-only",action="store_true")
    r.add_argument("--review-key");r.add_argument("--require-signed",action="store_true")
    r.add_argument("--local-runner","--local-subprocess","--allow-local-subprocess","--allow-local-runner",dest="local_runner",action="store_true",
                   help="Explicitly allow weaker local_subprocess isolation without Docker")
    r.add_argument("--isolation",choices=(d.ISOLATION_DOCKER,d.ISOLATION_LOCAL),default=None)
    r.add_argument("--target",default=None,help="Requested discovery target, e.g. discovery:uncovered_public_function:mod.py:example")
    w=sub.add_parser("worker");w.add_argument("--repo",type=Path,required=True);w.add_argument("--state",type=Path,required=True)
    for k in ("target","image","model"):w.add_argument("--"+k,required=True)
    w.add_argument("--rounds",type=int,required=True)
    w.add_argument("--local-runner","--local-subprocess","--allow-local-subprocess","--allow-local-runner",dest="local_runner",action="store_true")
    ev=sub.add_parser("verify-evidence",aliases=["evidence-verify"],help="Read-only verify one evidence record and report session chain state")
    ev.add_argument("--bundle",type=Path);ev.add_argument("--state",type=Path);ev.add_argument("--session");ev.add_argument("--record")
    ev.add_argument("--review-key");ev.add_argument("--public-key");ev.add_argument("--require-signed",action="store_true")
    a=p.parse_args()
    if getattr(a,"review_key",None) is None:
        a.review_key=d.take_inherited_review_key_path()
    if a.cmd in ("verify-evidence","evidence-verify"):return evidence.run_cli(a)
    if a.cmd=="worker":return worker(a)
    if not 1<=a.cycles<=8 or not 60<=a.session_seconds<=3600 or not 30<=a.agent_seconds<=600 or not 1<=a.rounds<=18 or not 0<=a.backoff<=86400:p.error("session budget")
    if a.engine=="ollama" and (not a.model or not re.fullmatch(r"[A-Za-z0-9_.:/-]{1,128}",a.model)):p.error("explicit existing model required")
    source,state=d.safe_state(a.repo,a.state)
    with (state/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        base=state/"experimental-repo";origin_path=state/"origin.json"
        if not base.exists():
            old,dirty=d.make_clone(source,base);d.atomic(origin_path,dict(source=str(source),commit=old,policy=VERSION,source_was_dirty=dirty))
        if base.is_symlink() or (base/".git").is_symlink() or not (base/".git").is_dir():raise ValueError("invalid experimental clone")
        origin=d.load(origin_path)
        if origin["source"]!=str(source) or origin["policy"]!=VERSION or d.git(base,"remote") or not d.promotion_clean(base):raise ValueError("persistent state mismatch")
        if d.git(base,"merge-base",origin["commit"],d.oid(base))!=origin["commit"]:raise ValueError("unexpected experimental ancestry")
        resume(base,state)
        last=d.load(state/"last.json") if (state/"last.json").exists() else None
        expected=(last.get("next_baseline") or last.get("baseline")) if last else origin["commit"]
        if expected!=d.oid(base):raise ValueError("experimental head not bound to last receipt")
        if a.rollback_experiment:return d.rollback(base,state,a.rollback_experiment,key_path=a.review_key,require_signed=a.require_signed)
        local=d.resolve_local_runner(a.local_runner,a.isolation)
        if local:image=None
        else:
            try:image=d.image_id()
            except (OSError,ValueError,subprocess.SubprocessError) as e:
                detail=str(e)+"; local_subprocess runner is disabled by default; enable explicitly with --local-runner"
                receipt=dict(id=uuid.uuid4().hex,status="infrastructure_unavailable",baseline=d.oid(base),error=detail,production_activated=False,finished_at=int(time.time()),**d.isolation_fields(local))
                receipt["waypoint_checkpoint"]=d.archive(state/"waypoints.sqlite",receipt)
                try:receipt["evidence_bundle"]=evidence.write_bundle(state,receipt,key_path=a.review_key,require_signed=a.require_signed)
                except ValueError as exc:receipt["evidence_error"]=str(exc)
                d.atomic(state/"last.json",receipt);print("BLOCKED",d.canonical(receipt),flush=True);return 2
        deadline=time.monotonic()+a.session_seconds;reports=[]
        if not a.audit_only:
            for _ in range(a.cycles):
                if (state/"pause").exists():
                    publish_status(state,dict(baseline=d.oid(base),backend=a.engine,status="paused",**d.isolation_fields(local)),"paused");break
                if time.monotonic()>=deadline or sum(x.stat().st_size for x in (state/"runs").rglob("*") if x.is_file())>MAX_STATE:break
                result=cycle(base,state,image,a.engine,a.model,a.agent_seconds,a.rounds,a.backoff,deadline,key_path=a.review_key,require_signed=a.require_signed,local_runner=local,discovery_target=a.target if len(reports)==0 else None);reports.append(result)
                if result["status"] in ("no_eligible_opportunity","no_reproduced_public_defect","infrastructure_unavailable","baseline_regression","error","budget_exhausted"):break
        audit=observe(base,image,deadline,local_runner=local)
        last_bundle=next((r.get("evidence_bundle") for r in reversed(reports)
                          if isinstance(r.get("evidence_bundle"),dict)),{})
        summary=dict(format="seth-development-status-v2",cycles=len(reports),verified=sum(r["status"]=="verified_candidate" for r in reports),
            targets=[r.get("target") for r in reports],statuses=[r["status"] for r in reports],initial_source=origin["commit"],
            experimental_head=d.oid(base),current_source=d.oid(source),source_advanced=d.oid(source)!=origin["commit"],audit=audit,backend=a.engine,production_activated=False,overall_intelligence="not measured",
            signature_algorithm=last_bundle.get("signature_algorithm"),key_id=last_bundle.get("key_id"),
            all_probes_passed=all(x["status"]=="passed" for x in all_results(audit)),**d.isolation_fields(local))
        d.atomic(state/"summary.json",summary);print("SUMMARY97",d.canonical({k:v for k,v in summary.items() if k!="audit"}),flush=True)
        return 0 if summary["all_probes_passed"] else 2
if __name__=="__main__":raise SystemExit(main())
