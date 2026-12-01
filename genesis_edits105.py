"""Generic AST transformations. No expected patches or hidden answers."""
import ast
import genesis_cogs105 as g
KINDS=("normalize","sibling-guard","peer-arity","arity-guard")
def span(source,n):
    lines=source.encode().splitlines(keepends=True)
    return sum(map(len,lines[:n.lineno-1]))+n.col_offset,sum(map(len,lines[:n.end_lineno-1]))+n.end_col_offset
def operation(path,source,n,replacement,kind):
    a,b=span(source,n);old=source.encode()[a:b].decode()
    o=dict(path=path,source_sha256=g.sha(source.encode()),start=a,end=b,preimage=old,replacement=replacement,kind=kind,line=n.lineno)
    return dict(o,id=g.digest(o))
def propose(root,c,graph,use_graph=True):
    g.validate(c);out=[]
    view=g.relevant(graph,c["entry"]);paths=view["paths"] if use_graph else sorted(c["scope"])
    paths=[p for p in paths if p in c["scope"]]
    if c["entry"][0] not in paths:paths.insert(0,c["entry"][0])
    peer=[]
    # Authorized peer modules may supply observed patterns, not candidate answers.
    if use_graph:
        for path in c["scope"]:
            for f in ast.parse(g.read(root,path)).body:
                if not isinstance(f,ast.FunctionDef):continue
                for n in f.body:
                    if isinstance(n,ast.If) and isinstance(n.test,ast.Compare) and len(n.test.ops)==1 and isinstance(n.test.ops[0],ast.NotEq) and isinstance(n.test.left,ast.Call) and isinstance(n.test.comparators[0],ast.Call):
                        if all(ast.unparse(z.func)=="len" and len(z.args)==1 and isinstance(z.args[0],ast.Name) for z in (n.test.left,n.test.comparators[0])) and n.body and isinstance(n.body[0],ast.Raise) and isinstance(n.body[0].exc,ast.Call) and ast.unparse(n.body[0].exc.func)=="ValueError":
                            peer.append((path,n.lineno,ast.unparse(n)))
    for path in paths:
        src=g.read(root,path).decode()
        for f in ast.parse(src).body:
            if not isinstance(f,ast.FunctionDef):continue
            if use_graph and (path,f.name)!=tuple(c["entry"]):continue
            if not use_graph and path==c["entry"][0] and f.name!=c["entry"][1]:continue
            members=[n for n in ast.walk(f) if isinstance(n,ast.Compare) and len(n.ops)==1 and isinstance(n.ops[0],ast.In) and isinstance(n.left,ast.Name) and isinstance(n.comparators[0],(ast.Set,ast.Tuple)) and all(isinstance(v,ast.Constant) and type(v.value) is str for v in n.comparators[0].elts)]
            for n in ast.walk(f):
                if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in ("lower","upper","casefold") and not n.args and isinstance(n.func.value,ast.Name):
                    a=ast.unparse(n.func.value);method=n.func.attr
                    for norm in ("strip","lstrip","rstrip"):
                        out.append(operation(path,src,n,a+"."+norm+"()."+method+"()","normalize"))
                if isinstance(n,ast.Call) and ast.unparse(n.func)=="keyword.iskeyword" and len(n.args)==1 and isinstance(n.args[0],ast.Name):
                    for m in members:
                        name=n.args[0].id
                        for op in ("or","and"):
                            out.append(operation(path,src,n,"("+ast.unparse(n)+" "+op+" "+name+" in "+ast.unparse(m.comparators[0])+")","sibling-guard"))
                if isinstance(n,ast.Call) and ast.unparse(n.func)=="zip" and len(n.args)==2 and all(isinstance(x,ast.Name) for x in n.args):
                    a,b=map(ast.unparse,n.args);first=f.body[0];indent=" "*first.col_offset
                    # Insert a guard without replacing the existing body (multi-line Try).
                    for cmp in ("!=","<",">","=="):
                        text="if len("+a+") "+cmp+" len("+b+"):\n"+indent+"    raise ValueError('Arity mismatch')\n"+indent+ast.get_source_segment(src,first)
                        out.append(operation(path,src,first,text,"peer-arity" if peer and cmp=="!=" else "arity-guard"))
    return list({o["id"]:o for o in out}.values()),peer
def apply(root,c,ops,allowed,*,kinds=KINDS):
    g.validate(c);g.need(type(ops) is list and 1<=len(ops)<=4,"operation count")
    # Only exact operations emitted by the trusted enumerator are accepted.
    permitted={o["id"]:o for o in allowed};changed={}
    for o in ops:
        g.need(o["id"] in permitted and o==permitted[o["id"]],"operation identity")
        g.need(o["path"] in c["scope"] and o["source_sha256"]==c["scope"][o["path"]] and o["kind"] in kinds,"operation scope")
        changed.setdefault(o["path"],[]).append(o)
    result={}
    for path,items in changed.items():
        data=g.read(root,path);g.need(g.sha(data)==c["scope"][path],"stale preimage");prev=len(data)
        for o in sorted(items,key=lambda v:v["start"],reverse=True):
            a,b=o["start"],o["end"];g.need(type(a) is int and type(b) is int and 0<=a<b<=prev and data[a:b].decode()==o["preimage"],"overlapping/stale operation");prev=a
            data=data[:a]+o["replacement"].encode()+data[b:]
        compile(data,path,"exec",dont_inherit=True);result[path]=data.decode()
    return result
