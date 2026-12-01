"""Cognition: role-bound AST hypotheses and review-only multi-file construction.
No hidden evaluator, arbitrary generated code, owner filesystem or network authority.
Reuses Genesis content graph, byte-span operation IDs and preimage admission."""
import ast,copy,itertools,json,random,hashlib,sys,symtable
from pathlib import Path
import genesis_cogs105 as g,genesis_edits105 as e,topics
CMP=(ast.Eq,ast.NotEq,ast.Lt,ast.LtE,ast.Gt,ast.GtE)
BIN=(ast.Add,ast.Sub,ast.Mult,ast.FloorDiv,ast.Mod)
KINDS=("cog-compare","cog-arithmetic","cog-cleanup")
TOPIC="Cognition verified calibration patterns"
SCHEMA="cognition-pattern-v1"
def need(ok,msg):g.need(ok,msg)
def read(path):
    return json.loads(Path(path).read_text())
def validate_task(t):
    need(t["category"]=="seeded-disposable" and 1<=len(t["files"])<=4,"fixture scope")
    need(t["entry"][0] in t["files"] and len(t["public"])<=24,"fixture contract")
    for p,src in t["files"].items():
        need(Path(p).name==p and p.endswith(".py") and not p.startswith(("test_","cognition_")) and len(src.encode())<8192,"fixture path")
        compile(src,p,"exec",dont_inherit=True)
    ids=[g.digest({k:v for k,v in r.items() if k!="expected"}) for r in t["public"]];need(len(ids)==len(set(ids)),"duplicate public inputs")
    return t
def materialize(root,t):
    validate_task(t);root.mkdir()
    for p,src in t["files"].items():(root/p).write_text(src)
def contract(root,t,base,budget):
    return g.contract(t["goal"],{p:g.sha(g.read(root,p)) for p in t["files"]},t["entry"],["all public result, process and error observations must agree","exact write scope; independent replay required"],t["public"],base,budget)
def lexical(source,path):
    """Symbol-table scope identity; no dynamic dispatch or lexical name-match proof."""
    root=symtable.symtable(source,path,"exec");out=[]
    def walk(table,parent):
        sid=g.digest([parent,path,table.get_name(),table.get_lineno(),table.get_type()])
        out.append(dict(id=sid,parent=parent,name=table.get_name(),line=table.get_lineno(),type=table.get_type(),symbols=[dict(name=s.get_name(),local=s.is_local(),global_=s.is_global(),free=s.is_free(),parameter=s.is_parameter(),imported=s.is_imported(),assigned=s.is_assigned()) for s in sorted(table.get_symbols(),key=lambda x:x.get_name())]))
        for c in table.get_children():walk(c,sid)
    walk(root,None);return out
def names_for(t):
    # Public API roots, including producer and consumer endpoints. No defect target symbol supplied.
    return {(r["module"]+".py",r["symbol"]) for r in t["public"]}
def role(n,f):
    if isinstance(n,ast.Name):
        params=[a.arg for a in f.args.args]
        return "arg:"+str(params.index(n.id)) if n.id in params else "local"
    if isinstance(n,ast.Constant):return "constant:"+type(n.value).__name__
    return type(n).__name__
def candidate(path,source,n,alt,kind,signature,action,owner):
    o=e.operation(path,source,n,ast.unparse(ast.fix_missing_locations(alt)),kind)
    return dict(operation=o,signature=signature,action=action,owner=owner)
def enumerate_ops(root,c,t):
    out=[];roots=names_for(t)
    for path in sorted(c["scope"]):
        source=g.read(root,path).decode()
        for f in ast.parse(source).body:
            if not isinstance(f,ast.FunctionDef) or (path,f.name) not in roots:continue
            params=[a.arg for a in f.args.args]
            for n in ast.walk(f):
                if isinstance(n,ast.Compare) and len(n.ops)==len(n.comparators)==1 and type(n.ops[0]) in CMP:
                    sig=dict(kind="compare",before=type(n.ops[0]).__name__,operands=[role(n.left,f),role(n.comparators[0],f)])
                    for cls in CMP:
                        if type(n.ops[0]) is cls:continue
                        alt=copy.deepcopy(n);alt.ops=[cls()]
                        out.append(candidate(path,source,n,alt,"cog-compare",sig,cls.__name__,f.name))
                elif isinstance(n,ast.BinOp) and type(n.op) in BIN:
                    sig=dict(kind="arithmetic",before=type(n.op).__name__,operands=[role(n.left,f),role(n.right,f)])
                    for cls in BIN:
                        if type(n.op) is cls:continue
                        alt=copy.deepcopy(n);alt.op=cls()
                        out.append(candidate(path,source,n,alt,"cog-arithmetic",sig,cls.__name__,f.name))
            # Abstract resource role: same receiver, call after effect, candidate finally regions.
            # Method spelling is never used to decide acquisition/release.
            def receiver(s):
                n=s.value if isinstance(s,(ast.Expr,ast.Assign)) else None
                return n.func.value.id if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name) and n.func.value.id in params else None
            for end,s in enumerate(f.body):
                r=receiver(s)
                if not r or not isinstance(s,ast.Expr) or s.value.args or s.value.keywords:continue
                for begin in range(end):
                    if receiver(f.body[begin])!=r:continue
                    region=f.body[begin:end]
                    if any(isinstance(q,(ast.Return,ast.Raise,ast.Try,ast.With,ast.For,ast.While)) for q in region):continue
                    # Only entire function rewrite (single span); fixed AST, no generated shell.
                    new=copy.deepcopy(f)
                    new.body=new.body[:begin]+[ast.Try(body=new.body[begin:end],handlers=[],orelse=[],finalbody=[new.body[end]])]+new.body[end+1:]
                    # Region preceded by same-receiver effect is the transferable prerequisite.
                    previous=begin>0 and receiver(f.body[begin-1])==r
                    sig=dict(kind="cleanup",receiver="arg:"+str(params.index(r)),preceded_by_effect=previous,region_has_assignment=any(isinstance(x,ast.Assign) for x in region),cleanup_last=all(isinstance(x,ast.Return) for x in f.body[end+1:]))
                    out.append(candidate(path,source,f,new,"cog-cleanup",sig,"finally",f.name))
    unique={x["operation"]["id"]:x for x in out}
    return [unique[k] for k in sorted(unique)]
def transactions(ops):
    singles=[(x,) for x in ops];pairs=[]
    for a,b in itertools.combinations(ops,2):
        if a["operation"]["path"]!=b["operation"]["path"]:pairs.append((a,b))
    need(len(singles)+len(pairs)<=128,"candidate bound")
    return [dict(id=g.digest([x["operation"]["id"] for x in p]),members=list(p)) for p in singles+pairs]
def apply(root,c,plan,allowed):
    need(plan in transactions(allowed),"unrecognized transaction")
    # Existing Genesis validates identity, path, source digest, overlap and compilation.
    # Extend its operation vocabulary locally without modifying global runtime permissions.
    # These are exact trusted enumerator outputs, not untrusted generated replacements.
    original=e.KINDS
    try:
        e.KINDS=original+KINDS
        for path,h in c["scope"].items():need(g.sha(g.read(root,path))==h,"stale project snapshot")
        edits=e.apply(root,c,[x["operation"] for x in plan["members"]],[x["operation"] for x in allowed])
        need(set(edits)=={x["operation"]["path"] for x in plan["members"]},"write set")
        return edits
    finally:e.KINDS=original
def symptom(rows,obs):
    # Observable mismatch types, not hidden oracle or family labels.
    result=set()
    for r,a,ok in zip(rows,obs["observed"],obs["mask"]):
        if ok:continue
        z=r["expected"]
        if r["kind"]=="resource" and isinstance(a,dict) and isinstance(z,dict):
            if a.get("events")!=z.get("events"):result.add("resource-events")
            if a.get("error")!=z.get("error"):result.add("resource-error")
        elif type(z) is bool or isinstance(z,str):result.add("decision")
        elif type(z) is int:result.add("numeric")
        else:result.add("other")
    return sorted(result)
def signature_match(pattern,member,symptoms):
    # A stale or incompatible pattern cannot assign an action.
    return pattern["schema"]==SCHEMA and pattern["status"]=="verified-calibration" and pattern["signature"]==member["signature"] and pattern["action"]==member["action"] and bool(set(pattern["symptoms"])&set(symptoms))
def learn(db,t,baseline,selected,validation,failed):
    need(selected and validation["passed"]==validation["total"] and baseline["passed"]<baseline["total"],"unverified experience")
    topics.create(db,TOPIC);ids=[]
    for m in selected["members"]:
        pattern=dict(schema=SCHEMA,status="verified-calibration",origin=t["id"],source=g.digest(t["files"]),invariant=t["goal"],signature=m["signature"],action=m["action"],symptoms=symptom(t["public"],baseline),postcondition="independent calibration cases satisfied",counterexamples=failed,observation=g.digest(baseline),verification=g.digest(validation),confidence="one calibration witness; hypothesis only",cost=1,limits="exact structural prerequisites and observed symptom intersection; not authority")
        body=g.canonical(pattern);kid=topics.note(db,TOPIC,"finding","Pattern "+g.digest(pattern),body);ids.append(kid)
    return ids
def memory(db):
    with topics.dbopen(db) as conn:
        rows=conn.execute("SELECT k.id,b.body,b.digest FROM topics t JOIN topic_knowledge tk ON t.id=tk.topic JOIN knowledge k ON k.id=tk.knowledge JOIN blobs b ON b.digest=k.digest WHERE t.name=? ORDER BY k.id",(TOPIC,)).fetchall()
    out=[]
    for kid,body,h in rows:
        need(g.sha(body.encode())==h,"Waypoint digest drift")
        p=json.loads(body)
        need(p["schema"]==SCHEMA,"pattern schema")
        out.append(dict(waypoint=kid,sha256=h,pattern=p))
    return out
def order(plans,patterns,symptoms,seed):
    # Identical seeded order for both arms before ranking; no target family labels.
    rng=random.Random(seed);rows=list(plans);rng.shuffle(rows)
    def score(p):
        matches=[]
        for m in p["members"]:
            matches.extend(x["waypoint"] for x in patterns if signature_match(x["pattern"],m,symptoms))
        return len({(i,j) for i,m in enumerate(p["members"]) for j in [1] if any(signature_match(x["pattern"],m,symptoms) for x in patterns)}),sorted(set(matches))
    ranked=[dict(plan=p,matches=score(p)[1],matched_members=score(p)[0]) for p in rows]
    # Prefer complete compositional binding, then partial evidence, then common seeded order.
    if patterns:ranked.sort(key=lambda r:(-r["matched_members"],-r["matched_members"]/len(r["plan"]["members"])))
    return ranked
