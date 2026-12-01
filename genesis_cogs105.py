"""Typed contracts, content-bound static cog graph, bounded construction.
Review-only; no inferred authority or dynamic call proof."""
import ast,hashlib,random,re
from pathlib import Path
import autogenesis_ledger104 as ledger
import project_structure as ps
def need(ok,msg):
    if not ok:raise ValueError(msg)
digest=ledger.digest
canonical=ledger.canonical
def sha(b):return hashlib.sha256(b).hexdigest()
def read(root,path):
    need(type(path) is str and re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*\.py",path),"path scope")
    return ps.read_source(Path(root)/path)
def contract(goal,paths,entry,requirements,examples,base,budget=24):
    need(type(goal) is str and 0<len(goal)<=2048,"goal")
    need(type(paths) is dict and 1<=len(paths)<=8 and all(re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*\.py",p) and re.fullmatch("[a-f0-9]{64}",h) for p,h in paths.items()),"paths")
    need(type(entry) is list and len(entry)==2 and entry[0] in paths and re.fullmatch(r"[A-Za-z_]\w*",entry[1]),"entry")
    need(type(requirements) is list and 1<=len(requirements)<=8 and all(type(x) is str and 0<len(x)<=512 for x in requirements),"requirements")
    need(type(examples) is list and 1<=len(examples)<=24,"examples")
    need(type(budget) is int and 1<=budget<=48 and re.fullmatch("[a-f0-9]{40}",base),"budget/base")
    return dict(format="naroth-cog-contract-v1",goal=goal,scope=paths,entry=entry,required=requirements,forbidden=["change tests or verifier","write live source","network or secrets","expand authority"],public=examples,base=base,budget=budget,authority="review-only-disposable",uncertainty=["dynamic behavior beyond witnesses"],provenance="explicit template; original text retained")
def validate(c):
    need(type(c) is dict and set(c)=={"format","goal","scope","entry","required","forbidden","public","base","budget","authority","uncertainty","provenance"},"schema")
    need(c==contract(c["goal"],c["scope"],c["entry"],c["required"],c["public"],c["base"],c["budget"]),"contract drift")
    return digest(c)
def graph(root,paths,previous=None):
    nodes={};edges=[];files={};old=(previous or {}).get("files",{})
    for path in sorted(paths):
        data=read(root,path);h=sha(data)
        if path in old and old[path]["sha256"]==h:
            files[path]=old[path];continue
        row=ps.inventory(data,path);need(row["status"]=="ok","source parse")
        relations=[]
        for f in ast.parse(data).body:
            if isinstance(f,ast.FunctionDef):
                for n in ast.walk(f):
                    if isinstance(n,ast.Name) and isinstance(n.ctx,(ast.Load,ast.Store)):
                        relations.append([f.name,"reads" if isinstance(n.ctx,ast.Load) else "writes",n.id,n.lineno])
        files[path]=dict(sha256=h,inventory=row,relations=relations)
    def node(kind,path,name,line,**kw):
        ident=digest([kind,path,files[path]["sha256"],name,line])
        nodes[ident]=dict(type=kind,path=path,name=name,line=line,source_sha256=files[path]["sha256"],**kw);return ident
    def edge(a,b,kind,line,trust):
        edges.append(dict(source=a,target=b,type=kind,line=line,trust=trust))
    modules={Path(p).stem:p for p in files};index={}
    for path,v in files.items():
        index[path,"<module>"]=node("file",path,path,1)
        for s in v["inventory"]["definitions"]:
            ident=node("symbol",path,s["name"],s["line"],job=s["kind"])
            index[path,s["name"]]=ident
            edge(index[path,"<module>"],ident,"owns",s["line"],"observed-ast")
    for path,v in files.items():
        imports={}
        for r in v["inventory"]["imports"]:
            if r["relative_level"]==0 and r["module"] in modules:
                target=modules[r["module"]];imports[r["alias"] or r["member"] or r["module"]]=(target,r["member"])
                edge(index.get((path,r["owner"]),index[path,"<module>"]),index[target,"<module>"],"depends_on",r["line"],"inferred-import-spelling")
        for r in v["inventory"]["calls"]:
            owner=index.get((path,r["owner"]),index[path,"<module>"]);callee=r["callee"];dest=index.get((path,callee))
            if callee:
                a,*tail=callee.split(".")
                if a in imports:
                    p,member=imports[a];dest=index.get((p,member or ".".join(tail))) or index[p,"<module>"]
            if dest is None:dest=node("unresolved-call",path,callee or "dynamic",r["line"])
            edge(owner,dest,"calls",r["line"],"inferred-spelling")
        for owner,kind,name,line in v["relations"]:
            a=index.get((path,owner),index[path,"<module>"]);b=node("value-spelling",path,owner+"."+name,line)
            edge(a,b,kind,line,"observed-ast")
    return dict(format="naroth-cog-graph-v1",files=files,nodes=nodes,edges=edges,scope="static spellings; dynamic binding unknown",reparsed=sum(p not in old or old[p]["sha256"]!=v["sha256"] for p,v in files.items()))
def relevant(g,entry):
    seeds=[k for k,n in g["nodes"].items() if (n["path"],n["name"])==tuple(entry)]
    need(len(seeds)==1,"entry missing or ambiguous")
    seen=set(seeds)
    for _ in range(2):
        seen|={e["target"] for e in g["edges"] if e["source"] in seen and e["type"] in ("calls","depends_on")}
    paths={entry[0]}|{g["nodes"][k]["path"] for k in seen}
    for e in g["edges"]:
        if e["type"]=="depends_on" and g["nodes"][e["source"]]["path"] in paths:paths.add(g["nodes"][e["target"]]["path"])
    return dict(entry=seeds[0],nodes=sorted(seen),paths=sorted(paths),edges=[e for e in g["edges"] if e["source"] in seen and e["target"] in seen])
def construct(target,count,values,seed=0):
    need(type(target) is int and type(count) is int and 1<=count<=8 and type(values) is list and 1<=len(values)<=4 and all(type(x) is int and 0<=x<=9 for x in values),"construction bounds")
    rng=random.Random(seed);front=[((),0)]
    for _ in range(count):
        nxt={}
        for seq,total in front:
            for value in values:
                k=total+value
                if k not in nxt or rng.random()<.5:nxt[k]=(seq+(value,),k)
        front=list(nxt.values())
    r=next((seq for seq,total in front if total==target),None)
    return dict(status="constructed" if r else "unsatisfied",value=target if r else None,literals=list(r) if r else [],expression="+".join(map(str,r)) if r else None,required_count=count,allowed_values=values)
def construction_check(expr,target,count,values):
    try:
        need(type(expr) is str and len(expr)<=128,"expression")
        tree=ast.parse(expr,mode="eval");nums=[]
        def walk(n):
            if type(n) is ast.Constant and type(n.value) is int and n.value in values:nums.append(n.value);return n.value
            need(type(n) is ast.BinOp and type(n.op) is ast.Add,"operation");return walk(n.left)+walk(n.right)
        out=walk(tree.body);return out==target and len(nums)==count
    except (ValueError,SyntaxError,TypeError,RecursionError):return False
def choose_plans(plans,seed,explore=False):
    good=[p for p in plans if p["authorized"] is True and p["feasible"] is True and p["extra_permissions"]==0]
    if not good:return None
    need(all(0<=p[k]<=1 for p in good for k in ("goal","learning","novelty","reversibility","cost","confidence")),"preference bounds")
    rank=lambda p:p["goal"]*4+p["confidence"]+p["reversibility"]+p["learning"]*.3-p["cost"]
    best=max(map(rank,good));top=[p for p in good if rank(p)>=best-(.15 if explore else 0)]
    return random.Random(seed).choice(sorted(top,key=lambda x:x["id"])) if explore else min(top,key=lambda x:x["id"])
