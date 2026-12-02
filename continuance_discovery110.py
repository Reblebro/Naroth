"""Bounded public-observation adapter for Continuance. Review only.

Reuses Genesis exact byte-span edits; candidate source runs only via Forge.
An external frozen contract is required by the installed entrypoint. Public
passing observations are not independent verification or permission to activate.
"""
import ast, copy, fcntl, json, os, re, shutil, sqlite3, symtable, tempfile, time
from pathlib import Path
import genesis_cogs105 as g
import genesis_edits105 as e

FORMAT = "naroth-public-discovery-v1"
EDITABLE = frozenset({"waypoints.py", "topics.py", "project_structure.py", "task_memory.py"})
READABLE = EDITABLE | {"settings.py"}
KINDS = ("sequence-order", "sequence-consumer", "comparison", "path-text-guard", "guard-order", "guard-type", "identity-scalar-guard", "identity-collection-guard")
PROFILE = "waypoint-nonutf8-path"
COMPARE = (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)
MAX_OPS = 32
MAX_PLANS = 64
need = g.need

SCENARIO="waypoint-task-scenario-v1"
SCENARIO_CALLS={
    ("waypoints","index"):(0,1),("waypoints","search"):(0,1),("waypoints","revision"):(0,),
    ("waypoints","query_terms"):(),
    ("topics","create"):(0,),("topics","register"):(0,2),("topics","refresh"):(0,),
    ("topics","search"):(0,),("topics","note"):(0,),("topics","link_revision"):(0,),
    ("topics","checkpoint"):(0,),("topics","read_checkpoint"):(0,),("topics","show"):(0,),
    ("topics","stats"):(0,),("topics","verify"):(0,),
    ("task_memory","create"):(0,1),("task_memory","save"):(0,1),
    ("task_memory","show"):(0,1),("task_memory","list_tasks"):(0,),
}
def scenario_need(ok,msg):
    if not ok:raise ValueError("scenario "+msg)

def scenario_path(value):
    scenario_need(type(value) is str and 1<=len(value)<=128 and
        all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}",p) for p in value.split("/")),"relative path")
    return value

def scenario_ref(value,prior):
    scenario_need(type(value) is list and 1<=len(value)<=6 and type(value[0]) is int and 0<=value[0]<prior,"reference")
    scenario_need(all(type(k) is int and 0<=k<=100 or type(k) is str and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}",k) for k in value[1:]),"projection")

def scenario_value(v,prior,depth=0):
    scenario_need(depth<=4,"value depth")
    if type(v) is dict:
        scenario_need(set(v)=={"ref"},"value reference only")
        scenario_ref(v["ref"],prior)
    elif type(v) is list:
        scenario_need(len(v)<=16,"list bound")
        for x in v:scenario_value(x,prior,depth+1)
    elif type(v) is str:
        scenario_need(len(v)<=4096,"string bound")
    elif type(v) is int:
        scenario_need(abs(v)<=2**53,"integer bound")
    else:
        scenario_need(v is None or type(v) in (bool,float),"scalar")

def scenario_validate(row,available):
    scenario_need(type(row["args"]) is list and len(row["args"])==1,"argument envelope")
    doc=row["args"][0]
    scenario_need(type(doc) is dict and set(doc)=={"dirs","files","steps","result"},"schema")
    scenario_need(len(json.dumps(doc,ensure_ascii=True,allow_nan=False).encode())<=10000,"byte bound")
    dirs,files,steps,results=(doc[k] for k in ("dirs","files","steps","result"))
    scenario_need(type(dirs) is list and len(dirs)<=8 and len(set(dirs))==len(dirs),"directories")
    for p in dirs:scenario_path(p)
    scenario_need(type(files) is dict and len(files)<=8,"files")
    for p,body in files.items():
        scenario_path(p);scenario_need(type(body) is str and len(body.encode("utf-8"))<=4096,"fixture body")
        scenario_need(p not in dirs,"file/directory overlap")
    scenario_need(type(steps) is list and 1<=len(steps)<=12,"step count")
    primary=(row["module"],row["api"]);observed=False
    for i,step in enumerate(steps):
        scenario_need(type(step) is dict and set(step)=={"module","api","args"},"step schema")
        scenario_need(type(step["module"]) is str and type(step["api"]) is str,"call name")
        key=(step["module"],step["api"])
        scenario_need(key in SCENARIO_CALLS and key[0]+".py" in available,"call scope")
        observed=observed or key==primary
        args=step["args"];positions=SCENARIO_CALLS[key]
        scenario_need(type(args) is list and len(args)<=8 and all(p<len(args) for p in positions),"call arguments")
        for j,v in enumerate(args):
            if j in positions:
                scenario_need(type(v) is dict and set(v)=={"path"},"path argument")
                scenario_path(v["path"])
            else:scenario_value(v,i)
    scenario_need(observed,"missing primary call")
    scenario_need(type(results) is list and 1<=len(results)<=8,"result count")
    for v in results:scenario_ref(v,len(steps))
    return doc

def contract(root, spec, base):
    need(type(spec) is dict and set(spec) == {"format", "goal", "scope", "dependencies", "public", "attempts"}, "public schema")
    need(spec["format"] == FORMAT, "public format")
    for k, allow in (("scope", EDITABLE), ("dependencies", READABLE)):
        seq = spec[k]
        need(type(seq) is list and len(seq) <= 4 and all(type(x) is str and x in allow for x in seq) and len(seq) == len(set(seq)), "source scope")
    need(spec["scope"] and not set(spec["scope"]) & set(spec["dependencies"]), "scope overlap")
    rows = spec["public"]
    need(type(rows) is list and 1 <= len(rows) <= 16 and len(g.canonical(rows)) <= 12000, "public bounds")
    for row in rows:
        need(type(row) is dict and set(row) in ({"module", "api", "args", "expected"}, {"module", "api", "args", "expected", "profile"}), "observation schema")
        if row.get("profile")==SCENARIO:
            scenario_validate(row,set(spec["scope"]+spec["dependencies"]))
        elif "profile" in row:
            need((row["profile"],row["module"],row["api"],row["args"]) == (PROFILE,"waypoints","index_in_transaction",[]), "unknown public fixture")
        need(type(row["module"]) is str and row["module"] + ".py" in spec["scope"], "public module")
        need(type(row["api"]) is str and re.fullmatch("[A-Za-z][A-Za-z0-9_]*", row["api"]) is not None, "public callable")
        need(type(row["args"]) is list and len(row["args"]) <= 8, "public arguments")
    keys = [g.digest({k: v for k, v in r.items() if k != "expected"}) for r in rows]
    need(len(keys) == len(set(keys)), "duplicate public inputs")
    need(type(spec["attempts"]) is int and 1 <= spec["attempts"] <= 8, "attempt budget")
    sources = {p: g.sha(g.read(root,p)) for p in spec["scope"] + spec["dependencies"]}
    entry = [rows[0]["module"] + ".py", rows[0]["api"]]
    c = g.contract(spec["goal"], {p:sources[p] for p in spec["scope"]}, entry,
                   ["all public observations agree", "exact preimages and independent replay"], rows, base, spec["attempts"])
    return c, sources

def check_snapshot(root, sources):
    for p, h in sources.items():
        need(g.sha(g.read(root,p)) == h, "stale source snapshot")

def lexical_roots(source, path):
    tree = ast.parse(source)
    symbols = symtable.symtable(source,path,"exec")
    for f in tree.body:
        if not isinstance(f, ast.FunctionDef) or f.decorator_list:
            continue
        tables = [t for t in symbols.get_children() if t.get_name() == f.name and t.get_lineno() == f.lineno]
        if len(tables) != 1 or sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name == f.name for n in tree.body) != 1:
            continue
        # Lexical identity, not a claim of dynamic call resolution.
        table = tables[0]
        yield f, symbols, table

def builtin_unshadowed(name, module, local):
    for table in (module,local):
        if name in table.get_identifiers():
            s = table.lookup(name)
            if s.is_assigned() or s.is_imported() or s.is_parameter() or s.is_free() or (table is local and s.is_local()):
                return False
    return True

def own_nodes(f):
    """Traverse the function's lexical body, not nested definitions or comprehensions."""
    stack=list(reversed(f.body))
    while stack:
        n=stack.pop()
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda,ast.ListComp,ast.SetComp,ast.DictComp,ast.GeneratorExp)):
            continue
        yield n
        stack.extend(reversed(list(ast.iter_child_nodes(n))))

def sequence_consumers(path,source,f,module,local):
    """Preserve unique admission bounds while deriving adjacency from real order.

    Recognize an explicit three-stage data dependency, not a filename or
    replacement lookup: bounded unique tokens -> admitted items -> adjacent
    pair consumer. Materialize the producer once; keep the existing bounds and
    consumer filters. Refuse ambiguous bindings or a different statement shape.
    """
    if not all(builtin_unshadowed(k,module,local) for k in ("list","dict","zip")):
        return []
    out=[]
    for i in range(len(f.body)-2):
        raw,terms,ret=f.body[i:i+3]
        if not (isinstance(raw,ast.Assign) and len(raw.targets)==1 and isinstance(raw.targets[0],ast.Name)
                and isinstance(raw.value,ast.Subscript) and isinstance(raw.value.slice,ast.Slice)
                and raw.value.slice.lower is None and raw.value.slice.step is None
                and isinstance(raw.value.slice.upper,ast.Constant) and type(raw.value.slice.upper.value) is int
                and 0<raw.value.slice.upper.value<=128):
            continue
        outer=raw.value.value
        if not (isinstance(outer,ast.Call) and isinstance(outer.func,ast.Name) and outer.func.id=="list"
                and len(outer.args)==1 and not outer.keywords):
            continue
        inner=outer.args[0]
        if not (isinstance(inner,ast.Call) and isinstance(inner.func,ast.Attribute)
                and isinstance(inner.func.value,ast.Name) and inner.func.value.id=="dict"
                and inner.func.attr=="fromkeys" and len(inner.args)==1 and not inner.keywords):
            continue
        if not (isinstance(terms,ast.Assign) and len(terms.targets)==1 and isinstance(terms.targets[0],ast.Name)
                and isinstance(terms.value,ast.ListComp) and len(terms.value.generators)==1
                and isinstance(terms.value.generators[0].iter,ast.Name)
                and terms.value.generators[0].iter.id==raw.targets[0].id and isinstance(ret,ast.Return)):
            continue
        t=terms.targets[0].id
        # The admitted value must be the original element, not a mapping.
        tc=terms.value
        if not (isinstance(tc.elt,ast.Name) and isinstance(tc.generators[0].target,ast.Name)
                and tc.elt.id==tc.generators[0].target.id):
            continue
        matches=[]
        for n in ast.walk(ret):
            if not (isinstance(n,ast.ListComp) and len(n.generators)==1):
                continue
            gen=n.generators[0];z=gen.iter
            if not (isinstance(z,ast.Call) and isinstance(z.func,ast.Name) and z.func.id=="zip"
                    and len(z.args)==2 and not z.keywords and isinstance(z.args[0],ast.Name)
                    and z.args[0].id==t and isinstance(z.args[1],ast.Subscript)
                    and isinstance(z.args[1].value,ast.Name) and z.args[1].value.id==t
                    and isinstance(z.args[1].slice,ast.Slice) and isinstance(z.args[1].slice.lower,ast.Constant)
                    and z.args[1].slice.lower.value==1 and z.args[1].slice.upper is None and z.args[1].slice.step is None
                    and isinstance(gen.target,ast.Tuple) and len(gen.target.elts)==2
                    and all(isinstance(x,ast.Name) for x in gen.target.elts)
                    and len({x.id for x in gen.target.elts}|{t})==3):
                continue
            matches.append((n.lineno,n.col_offset))
        if len(matches)!=1:
            continue
        new=copy.deepcopy(f)
        names={n.id for n in ast.walk(f) if isinstance(n,ast.Name)}|set(local.get_identifiers())|set(module.get_identifiers())
        name="_naroth_ordered"
        while name in names:
            name+="_"
        producer=new.body[i].value.value.args[0]
        init=ast.Assign(targets=[ast.Name(id=name,ctx=ast.Store())],value=ast.Call(func=ast.Name(id="list",ctx=ast.Load()),args=[producer.args[0]],keywords=[]))
        producer.args=[ast.Name(id=name,ctx=ast.Load())]
        match=[n for n in ast.walk(new.body[i+2]) if isinstance(n,ast.ListComp) and (n.lineno,n.col_offset)==matches[0]][0]
        gen=match.generators[0]
        gen.iter.args=[ast.Name(id=name,ctx=ast.Load()),ast.Subscript(value=ast.Name(id=name,ctx=ast.Load()),slice=ast.Slice(lower=ast.Constant(value=1)),ctx=ast.Load())]
        gen.ifs=[ast.Compare(left=ast.Name(id=x.id,ctx=ast.Load()),ops=[ast.In()],comparators=[ast.Name(id=t,ctx=ast.Load())]) for x in gen.target.elts]+gen.ifs
        new.body.insert(i,init)
        out.append(e.operation(path,source,f,ast.unparse(ast.fix_missing_locations(new)),"sequence-consumer"))
    return out

def path_guards(path,source,f,module,local):
    # A path-to-text conversion followed by storage may reject non-UTF8
    # filesystem names. Offer a validation-and-skip guard only at a loop's
    # direct statement boundary, where skipping this item is well-defined.
    if not builtin_unshadowed("UnicodeError",module,local):
        return []
    out=[]
    for loop in own_nodes(f):
        if not isinstance(loop,(ast.For,ast.While)):
            continue
        counters=set()
        for n in ast.walk(loop):
            if isinstance(n,(ast.If,ast.ExceptHandler)):
                for i,a in enumerate(n.body):
                    if (isinstance(a,ast.AugAssign) and isinstance(a.target,ast.Name)
                        and isinstance(a.op,ast.Add) and isinstance(a.value,ast.Constant)
                        and type(a.value.value) is int and a.value.value==1
                        and any(isinstance(b,ast.Continue) for b in n.body[i+1:])):
                        counters.add(a.target.id)
        for i,n in enumerate(loop.body):
            if not (isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name)
                    and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Attribute)
                    and n.value.func.attr=="as_posix" and not n.value.args and not n.value.keywords):
                continue
            # Preserve other statements on the same physical line, rather
            # than accidentally moving a semicolon suffix into the except arm.
            if n.lineno!=n.end_lineno:
                continue
            tail=[]
            for s in loop.body[i+1:]:
                if s.lineno!=n.lineno:
                    break
                if s.end_lineno!=n.lineno:
                    tail=None;break
                tail.append(s)
            if tail is None:
                continue
            span=ast.copy_location(ast.Pass(),n)
            if tail:
                span.end_lineno=tail[-1].end_lineno;span.end_col_offset=tail[-1].end_col_offset
            indent=" "*n.col_offset;name=n.targets[0].id
            choices=[None]
            if len(counters)==1 and name not in counters:
                choices=[next(iter(counters)),None]
            for counter in choices:
                lines=[ast.get_source_segment(source,n),"try:", "    "+name+".encode('utf-8')","except UnicodeError:"]
                if counter is not None:
                    lines.append("    "+counter+" += 1")
                lines.append("    continue")
                lines.extend(ast.get_source_segment(source,s) for s in tail)
                out.append(e.operation(path,source,span,("\n"+indent).join(lines),"path-text-guard"))
    return out

TRACE_FORMAT="naroth-public-trace-v1"
TRACE_CAPS={"functions":64,"edges":64,"lines":160,"errors":16}

def validate_trace(trace,rows,sources,work):
    need(type(trace) is dict and set(trace)=={"format","paths","cases"} and trace["format"]==TRACE_FORMAT,"trace schema")
    paths=trace["paths"]
    need(paths==sorted(sources) and type(trace["cases"]) is list and len(trace["cases"])==len(rows),"trace scope")
    bounds=[max(1,len(g.read(work,p).splitlines())) for p in paths]
    counts={k:0 for k in TRACE_CAPS}
    def coordinate(i,line):
        return type(i) is int and type(line) is int and 0<=i<len(bounds) and 1<=line<=bounds[i]
    for case in trace["cases"]:
        need(type(case) is dict and set(case)==set(TRACE_CAPS)|{"truncated"} and type(case["truncated"]) is bool,"trace case")
        for k,cap in TRACE_CAPS.items():
            seq=case[k];need(type(seq) is list,"trace entries");counts[k]+=len(seq)
            need(counts[k]<=cap and len({g.digest(x) for x in seq})==len(seq),"trace bound")
            for x in seq:
                need(type(x) is list and len(x)=={"functions":2,"edges":4,"lines":3,"errors":4}[k] and coordinate(x[0],x[1]),"trace coordinate")
                if k=="edges":
                    need(coordinate(x[2],x[3]),"trace edge")
                elif k in ("lines","errors"):
                    need(coordinate(x[0],x[2]),"trace line")
                    if k=="errors":
                        need(type(x[3]) is str and re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]{0,63}",x[3]),"trace exception")
    return trace

def dynamic_scope(root,c,baseline):
    """Bind observed call edges to exact AST identities in editable sources.

    Only failed public cases can expand the investigation. An observed edge
    is evidence of one execution, not proof of all dynamic paths. Missing or
    truncated trace never proves a function was not involved.
    """
    mask=validate_observation(c["public"],baseline)
    direct={(r["module"]+".py",r["api"]) for r,ok in zip(c["public"],mask) if not ok}
    trace=baseline.get("trace")
    if not trace:
        return dict(roots=[list(x) for x in sorted(direct)],reachable=[],edges=[],failed_cases=[i for i,ok in enumerate(mask) if not ok],trace="unavailable")
    paths=trace["paths"];ids={}
    for path in c["scope"]:
        for f,_,_ in lexical_roots(g.read(root,path).decode(),path):
            if path in paths:
                ids[(paths.index(path),f.lineno)]=(path,f.name)
    reachable=set();edges=set();failed=[];truncated=False
    for i,(row,ok,case) in enumerate(zip(c["public"],mask,trace["cases"])):
        if ok:
            continue
        failed.append(i);truncated=truncated or case["truncated"]
        entry=(row["module"]+".py",row["api"])
        seen={key for key,name in ids.items() if name==entry}
        actual={tuple(x) for x in case["functions"]}
        seen&=actual
        links={(tuple(x[:2]),tuple(x[2:])) for x in case["edges"] if tuple(x[:2]) in ids and tuple(x[2:]) in ids}
        # Follow observed edges only, and only through explicitly editable
        # top-level functions. No traversal through a read-only dependency.
        frontier=set(seen)
        while frontier:
            following={b for a,b in links if a in frontier and b not in seen}
            seen|=following;frontier=following
        reachable|={ids[k] for k in seen}
        edges|={(ids[a],ids[b]) for a,b in links if a in seen and b in seen}
    return dict(roots=[list(x) for x in sorted(direct)],reachable=[list(x) for x in sorted(reachable-direct)],
                edges=[[list(a),list(b)] for a,b in sorted(edges)],failed_cases=failed,
                trace="partial" if truncated else "observed",trace_sha256=g.digest(trace),
                attribution="public execution only; no hidden behavioral verdict")

def operation_binding(root,c,baseline,op):
    trace=baseline.get("trace")
    if not trace or op["path"] not in trace["paths"]:
        return dict(operation=op["id"],cases=[],status="unobserved")
    idx=trace["paths"].index(op["path"]);first=op["line"]
    last=first+op["preimage"].count("\n")
    cases=[i for i,(ok,case) in enumerate(zip(baseline["mask"],trace["cases"])) if not ok
           and any(x[0]==idx and first<=x[2]<=last for x in case["lines"])]
    return dict(operation=op["id"],cases=cases,status="executed-span" if cases else "unobserved",
                trace_sha256=g.digest(trace))

def validation_guards(path,source,f,module,local):
    """Generic structural alternatives for early return and input admission.
    Preserve the raised exception and original predicate; no target constants
    or replacement source obtained from tests.
    """
    out=[]
    def raise_guard(n):
        return (isinstance(n,ast.If) and not n.orelse and len(n.body)==1
                and isinstance(n.body[0],ast.Raise) and isinstance(n.body[0].exc,ast.Call)
                and isinstance(n.body[0].exc.func,ast.Name)
                and n.body[0].exc.func.id in ("ValueError","TypeError")
                and builtin_unshadowed(n.body[0].exc.func.id,module,local))
    def safe_test(n):
        # Simple built-in predicates only: no calls into candidate helpers,
        # attribute access, mutation, comprehensions or arbitrary evaluation.
        for x in ast.walk(n):
            if isinstance(x,ast.Call):
                if not (isinstance(x.func,ast.Name) and x.func.id in ("type","len","isinstance")
                        and builtin_unshadowed(x.func.id,module,local) and not x.keywords):
                    return False
            elif not isinstance(x,(ast.Name,ast.Load,ast.Constant,ast.Tuple,ast.BoolOp,ast.UnaryOp,ast.Compare,
                                    ast.And,ast.Or,ast.Not,ast.cmpop)):
                return False
        return True
    for i,n in enumerate(f.body):
        if raise_guard(n) and safe_test(n.test):
            # Adjacent no-effect early return must not necessarily bypass
            # argument validation. Offer both original and swapped order.
            if i and isinstance(f.body[i-1],ast.If):
                prev=f.body[i-1]
                if (not prev.orelse and len(prev.body)==1 and isinstance(prev.body[0],ast.Return)
                    and isinstance(prev.body[0].value,(ast.Constant,ast.List,ast.Tuple,ast.Dict))
                    and not any(isinstance(x,ast.Call) for x in ast.walk(prev.body[0]))
                    and safe_test(prev.test) and prev.end_lineno<n.lineno):
                    a,b=e.span(source,prev);c,d=e.span(source,n)
                    if not source.encode()[b:c].strip():
                        span=ast.copy_location(ast.Pass(),prev)
                        span.end_lineno=n.end_lineno;span.end_col_offset=n.end_col_offset
                        text=ast.get_source_segment(source,n)+"\n"+" "*prev.col_offset+ast.get_source_segment(source,prev)
                        out.append(e.operation(path,source,span,text,"guard-order"))
            # A bounded exact-integer parameter may need validation before
            # numerical comparison (bool is an int subclass). Both exact-type
            # and isinstance alternatives are hypotheses, not requirements.
            test=n.test
            if not (isinstance(test,ast.UnaryOp) and isinstance(test.op,ast.Not)
                    and isinstance(test.operand,ast.Compare)):
                continue
            cmp=test.operand
            if not (len(cmp.ops)==len(cmp.comparators)==2 and all(isinstance(x,(ast.Lt,ast.LtE)) for x in cmp.ops)
                    and isinstance(cmp.comparators[0],ast.Name) and isinstance(cmp.left,ast.Constant)
                    and isinstance(cmp.comparators[1],ast.Constant)
                    and type(cmp.left.value) is type(cmp.comparators[1].value) is int):
                continue
            name=cmp.comparators[0].id
            args={a.arg for a in f.args.posonlyargs+f.args.args+f.args.kwonlyargs}
            if name not in args or not all(builtin_unshadowed(k,module,local) for k in ("type","int","isinstance")):
                continue
            for guard in ("type("+name+") is not int","not isinstance("+name+", int)"):
                out.append(e.operation(path,source,test,guard+" or "+ast.unparse(test),"guard-type"))
    return out

def identity_catalog(root,c):
    """Find parameter roles bound to a literal integer-primary-key lookup.

    Restricted SQL grammar, unique top-level definitions, one placeholder.
    This identifies a plausible typed identity contract, not SQL execution,
    database reflection or proof that every 'id' in arbitrary code is int.
    """
    result={}
    for path in sorted(c["scope"]):
        source=g.read(root,path).decode()
        integer_pk=bool(re.search(r"\bid\s+INTEGER\s+PRIMARY\s+KEY\b",source,re.I))
        for f,_,_ in lexical_roots(source,path):
            params=[x.arg for x in f.args.posonlyargs+f.args.args]
            positions=set()
            for node in own_nodes(f):
                if not (isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=="execute"
                    and len(node.args)==2 and not node.keywords
                    and isinstance(node.args[0],ast.Constant) and type(node.args[0].value) is str
                    and isinstance(node.args[1],ast.Tuple) and len(node.args[1].elts)==1
                    and isinstance(node.args[1].elts[0],ast.Name)):
                    continue
                sql=node.args[0].value
                match=re.search(r"\bWHERE\s+(?:[A-Za-z_]\w*\.)?(id|rowid)\s*=\s*\?\s*;?\s*$",sql,re.I)
                name=node.args[1].elts[0].id
                if (sql.lstrip().upper().startswith("SELECT ") and sql.count("?")==1 and match
                    and (match.group(1).lower()=="rowid" or integer_pk) and name in params):
                    positions.add(params.index(name))
            if positions:
                result[path,f.name]=tuple(sorted(positions))
    return result

def identity_guards(path,source,f,module,local,catalog):
    out=[]
    if not all(builtin_unshadowed(x,module,local) for x in ("type","int","ValueError")):
        return out
    params=[x.arg for x in f.args.posonlyargs+f.args.args]
    first=next((n for i,n in enumerate(f.body) if not (i==0 and isinstance(n,ast.Expr)
        and isinstance(n.value,ast.Constant) and type(n.value.value) is str)),None)
    if first is not None:
        for position in catalog.get((path,f.name),()):
            name=params[position];indent=" "*first.col_offset
            text=(f"if type({name}) is not int or {name} <= 0:\n"
                  +indent+"    raise ValueError('Expected positive integer identity')\n"
                  +indent+ast.get_source_segment(source,first))
            out.append(e.operation(path,source,first,text,"identity-scalar-guard"))
    if not all(builtin_unshadowed(x,module,local) for x in ("set","sorted")):
        return out
    # Resolve only unshadowed literal module imports and direct positional
    # calls to a catalogued identity consumer. No dynamic attribute inference.
    aliases={}
    for node in ast.parse(source).body:
        if isinstance(node,ast.Import):
            for item in node.names:
                if "." not in item.name:
                    aliases.setdefault(item.asname or item.name,[]).append(item.name+".py")
    def consumer(call,variable):
        if not (isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute)
                and isinstance(call.func.value,ast.Name)):
            return False
        alias=call.func.value.id;paths=aliases.get(alias,[])
        if len(paths)!=1 or alias not in module.get_identifiers():
            return False
        ms=module.lookup(alias)
        if not ms.is_imported() or ms.is_assigned():
            return False
        if alias in local.get_identifiers():
            ls=local.lookup(alias)
            if ls.is_assigned() or ls.is_imported() or ls.is_parameter() or ls.is_free() or ls.is_local():
                return False
        return any(i<len(call.args) and isinstance(call.args[i],ast.Name) and call.args[i].id==variable
                   for i in catalog.get((paths[0],call.func.attr),()))
    names={n.id for n in ast.walk(f) if isinstance(n,ast.Name)}|set(local.get_identifiers())|set(module.get_identifiers())
    def fresh(stem):
        while stem in names:stem+="_"
        names.add(stem);return stem
    for loop in own_nodes(f):
        if not (isinstance(loop,ast.For) and isinstance(loop.target,ast.Name)
                and isinstance(loop.iter,ast.Call) and isinstance(loop.iter.func,ast.Name)
                and loop.iter.func.id=="sorted" and len(loop.iter.args)==1 and not loop.iter.keywords):
            continue
        dedup=loop.iter.args[0]
        if not (isinstance(dedup,ast.Call) and isinstance(dedup.func,ast.Name) and dedup.func.id=="set"
                and len(dedup.args)==1 and not dedup.keywords and isinstance(dedup.args[0],ast.Name)
                and dedup.args[0].id in params and loop.body):
            continue
        initial=loop.body[0]
        if not isinstance(initial,(ast.Assign,ast.Expr)) or not consumer(initial.value,loop.target.id):
            continue
        # Validate each value before set insertion. Stream the iterable once,
        # preserve valid duplicate semantics and avoid a second materialized
        # copy of a potentially large iterable.
        name=dedup.args[0].id;bucket=fresh("_naroth_ids");item=fresh("_naroth_id")
        a,b=e.span(source,loop);x,y=e.span(source,dedup);raw=source.encode()
        body=(raw[a:x]+bucket.encode()+raw[y:b]).decode()
        indent=" "*loop.col_offset
        prefix=(bucket+" = set()\n"+indent+"for "+item+" in "+name+":\n"
                +indent+"    if type("+item+") is not int or "+item+" <= 0:\n"
                +indent+"        raise ValueError('Expected positive integer identity')\n"
                +indent+"    "+bucket+".add("+item+")\n"+indent)
        out.append(e.operation(path,source,loop,prefix+body,"identity-collection-guard"))
    return out

def enumerate_ops(root, c, baseline):
    rows = c["public"]
    need(len(baseline["mask"]) == len(rows), "baseline size")
    failing = {(r["module"] + ".py", r["api"]) for r, ok in zip(rows,baseline["mask"]) if not ok}
    if baseline.get("trace"):
        scope=dynamic_scope(root,c,baseline)
        failing|={tuple(x) for x in scope["reachable"]}
    out = []
    identities=identity_catalog(root,c)
    for path in sorted(c["scope"]):
        source = g.read(root,path).decode()
        for f, module, local in lexical_roots(source,path):
            if (path,f.name) not in failing:
                continue
            out.extend(identity_guards(path,source,f,module,local,identities))
            out.extend(validation_guards(path,source,f,module,local))
            out.extend(path_guards(path,source,f,module,local))
            out.extend(sequence_consumers(path,source,f,module,local))
            # Ordered traversal keeps construction reproducible. A unique-token
            # materialization before a later consumer may erase multiplicity.
            # Competing alternatives keep the original input or list materialization.
            for n in own_nodes(f):
                if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id == "list" and len(n.args) == 1 and not n.keywords:
                    a = n.args[0]
                    if (isinstance(a,ast.Call) and isinstance(a.func,ast.Attribute)
                        and isinstance(a.func.value,ast.Name) and a.func.value.id == "dict" and a.func.attr == "fromkeys"
                        and len(a.args) == 1 and not a.keywords and all(builtin_unshadowed(k,module,local) for k in ("list","dict"))):
                        for replacement in ("list(" + ast.unparse(a.args[0]) + ")", ast.unparse(a.args[0])):
                            out.append(e.operation(path,source,n,replacement,"sequence-order"))
            # Comparisons are hypotheses, not inferred truth. Do not alter
            # nested lexical bindings or generate arbitrary code.
            for n in own_nodes(f):
                if isinstance(n,ast.Compare) and len(n.ops) == len(n.comparators) == 1 and type(n.ops[0]) in COMPARE:
                    for op in COMPARE:
                        if type(n.ops[0]) is op:
                            continue
                        alt = copy.deepcopy(n); alt.ops = [op()]
                        out.append(e.operation(path,source,n,ast.unparse(alt),"comparison"))
                        if len(out) >= MAX_OPS:
                            break
                if len(out) >= MAX_OPS:
                    break
            if len(out) >= MAX_OPS:
                break
        if len(out) >= MAX_OPS:
            break
    return list({o["id"]:o for o in out[:MAX_OPS]}.values())

def transactions(ops):
    # Bounded candidate universe, balanced across distinct path pairs.
    # A pair is not executed or selected until both single halves have
    # independently failed the same public contract on the exact parent.
    need(len(ops) <= MAX_OPS, "operation bound")
    out=[[o] for o in ops];groups={}
    for i,a in enumerate(ops):
        for b in ops[i+1:]:
            if a["path"]!=b["path"]:
                key=tuple(sorted((a["path"],b["path"])))
                groups.setdefault(key,[]).append([a,b])
    while groups and len(out)<MAX_PLANS:
        for key in list(groups):
            if len(out)>=MAX_PLANS:
                break
            out.append(groups[key].pop(0))
            if not groups[key]:
                del groups[key]
    return out

def construct(root,c,sources,ops,allowed):
    check_snapshot(root,sources)
    need(ops in transactions(allowed), "unknown transaction")
    changes = e.apply(root,c,ops,allowed,kinds=KINDS)
    need(set(changes) == {o["path"] for o in ops}, "partial write set")
    check_snapshot(root,sources)
    return changes

def observe(root,image,rows,sources,changes=None):
    import self_develop96 as d
    check_snapshot(root,sources)
    with tempfile.TemporaryDirectory(prefix="naroth-discovery-") as tmp:
        tmp=Path(tmp); work=tmp/"work"; checks=tmp/"checks"; work.mkdir(); checks.mkdir()
        for p,h in sources.items():
            data=g.read(root,p); need(g.sha(data)==h,"stale observation")
            (work/p).write_bytes(data)
        for p,s in (changes or {}).items():
            need(p in sources and p in EDITABLE,"observation scope")
            (work/p).write_text(s,encoding="utf-8")
        trusted=Path(__file__).resolve().parent
        shutil.copyfile(trusted/"continuance_probe108.py",checks/"probe.py")
        if any(r.get("profile")==PROFILE for r in rows):
            shutil.copyfile(trusted/"continuance_public110.py",checks/"public_index_probe.py")
        (checks/"cases.json").write_text(g.canonical([{k:v for k,v in r.items() if k!="expected"} for r in rows]))
        (checks/"trace.json").write_text(g.canonical(dict(paths=sorted(sources))))
        r=d.sandbox(work,checks,"regression",image,timeout=15); x=r.get("receipt")
        need(r["status"]=="passed" and type(x) is dict and set(x)=={"suite","tests","passed","observed","trace"}, "observer infrastructure")
        trace=validate_trace(x["trace"],rows,sources,work)
        need(type(x["observed"]) is list and len(x["observed"])==len(rows),"observation size")
        mask=[g.canonical(a)==g.canonical(b["expected"]) for a,b in zip(x["observed"],rows)]
        check_snapshot(root,sources)
        return dict(mask=mask,passed=sum(mask),total=len(rows),observed=x["observed"],trace=trace,sources={p:g.sha((work/p).read_bytes()) for p in sources},inputs=g.digest(rows),seconds=r["seconds"],image=image)

def validate_observation(rows, obs):
    need(type(obs) is dict and type(obs.get("observed")) is list and len(obs["observed"])==len(rows),"observation rows")
    mask=[g.canonical(a)==g.canonical(r["expected"]) for a,r in zip(obs["observed"],rows)]
    need(type(obs.get("mask")) is list and all(type(x) is bool for x in obs["mask"]) and obs["mask"]==mask
         and type(obs.get("total")) is int and obs["total"]==len(rows)
         and type(obs.get("passed")) is int and obs["passed"]==sum(mask),"observation receipt")
    if "inputs" in obs:
        need(obs["inputs"]==g.digest(rows),"observation input drift")
    return mask

def healthy_control(c,sources,baseline):
    """Only observations that actually passed on this parent become controls.
    A failing observation is neither a preserved invariant nor an answer.
    """
    mask=validate_observation(c["public"],baseline)
    rows=[r for r,ok in zip(c["public"],mask) if ok]
    if not rows:
        return None
    return dict(contract_sha256=g.digest(c),baseline_sha256=g.digest(baseline),
                rows_sha256=g.digest(rows),rows=rows,sources=dict(sources))

MEMORY_TOPIC="Continuance causal comparison experience"
MEMORY_SCHEMA="naroth-causal-comparison-v1"
MAX_MEMORY=256

def comparison_signature(op):
    # No replacement code, identifiers, constants, task text or answers are
    # stored in a reusable memory note. Only conservative structural roles.
    if op["kind"]!="comparison":
        return None
    try:
        before=ast.parse(op["preimage"],mode="eval").body
        after=ast.parse(op["replacement"],mode="eval").body
    except (SyntaxError,ValueError):
        return None
    if not all(isinstance(x,ast.Compare) and len(x.ops)==len(x.comparators)==1 and type(x.ops[0]) in COMPARE for x in (before,after)):
        return None
    if type(before.ops[0]) is type(after.ops[0]):
        return None
    def role(n):
        if isinstance(n,ast.Name):
            return "name"
        if isinstance(n,ast.Constant) and type(n.value) in (bool,int,float,str):
            return "literal:"+type(n.value).__name__
        return None
    operands=[before.left,before.comparators[0]]
    if [ast.dump(x) for x in operands]!=[ast.dump(after.left),ast.dump(after.comparators[0])]:
        return None
    roles=[role(x) for x in operands]
    if not all(roles) or "name" not in roles:
        return None
    if isinstance(operands[0],ast.Name) and isinstance(operands[1],ast.Name) and operands[0].id==operands[1].id:
        return None
    return dict(before=type(before.ops[0]).__name__,after=type(after.ops[0]).__name__,roles=roles)

def comparison_context(c,baseline,op):
    sig=comparison_signature(op)
    if sig is None:
        return None
    mask=validate_observation(c["public"],baseline)
    roots={(r["module"]+".py",r["api"]) for r,ok in zip(c["public"],mask) if not ok}
    # No attribution across multiple failing entrypoints or other paths.
    if len(roots)!=1 or next(iter(roots))[0]!=op["path"]:
        return None
    api=next(iter(roots))[1]
    if any(r["api"]!=api or r["module"]+".py"!=op["path"] or "profile" in r for r in c["public"]):
        return None
    symptoms=set()
    for row,a,ok in zip(c["public"],baseline["observed"],mask):
        if not ok:
            if type(a) is not bool or type(row["expected"]) is not bool:
                return None
            symptoms.add("true-to-false" if a else "false-to-true")
    if not symptoms:
        return None
    # Ignore API spelling when detecting reused inputs. Values appear only
    # in this one-way digest, never in a transferable note.
    return dict(signature=sig,symptoms=sorted(symptoms),source=op["source_sha256"],
                inputs=g.digest(sorted(g.digest(r["args"]) for r in c["public"])))

def experience(task,events):
    """Derive narrow public evidence from actual durable stage receipts."""
    r=events["reproduced"];c=r["contract"];g.validate(c)
    b=r["baseline"];validate_observation(c["public"],b)
    tested=events["tested"];allowed=events["proposed"]["operations"]
    by_id={o["id"]:o for o in allowed}
    out=[]
    if tested["status"]=="interrupted":
        return out
    for attempt in tested["attempts"]:
        ids=attempt.get("operations",[])
        if len(ids)!=1 or ids[0] not in by_id:
            continue
        op=by_id[ids[0]]
        need(g.digest({k:v for k,v in op.items() if k!="id"})==op["id"] and c["scope"].get(op["path"])==op["source_sha256"],"memory operation identity")
        context=comparison_context(c,b,op)
        if context is None:
            continue
        mask=validate_observation(c["public"],attempt["observation"])
        status=attempt["status"]
        if status=="public-pass":
            selected=tested.get("selected")
            need(all(mask) and selected and selected["operations"]==[op] and tested["status"]=="public_candidate","memory positive receipt")
            polarity="supports"
        elif status=="rejected":
            need(not all(mask),"memory rejection receipt");polarity="disconfirms"
        elif status=="control-regression":
            need(all(mask) and any(x["status"]=="regressed" for x in attempt.get("controls",[])),"memory control receipt");polarity="disconfirms"
        else:
            continue
        out.append(dict(schema=MEMORY_SCHEMA,task=task,contract=g.digest(c),tested=g.digest(tested),
                        attempt=g.digest(attempt),polarity=polarity,**context,
                        authority="public-observation-only"))
    return out

def remember(path,task,events):
    import topics
    rows=experience(task,events)
    if not rows:
        return []
    topics.create(path,MEMORY_TOPIC)
    return [topics.note(path,MEMORY_TOPIC,"finding" if r["polarity"]=="supports" else "failure",
                        "Causal evidence "+g.digest(r),g.canonical(r)) for r in rows]

def read_memory(path,ledger_db):
    """Reject unlinked or altered notes. Evidence has no approval authority."""
    import topics,autogenesis_ledger104 as ledger
    path=Path(path)
    if not path.exists():
        return [],"empty"
    try:
        with topics.dbopen(path) as db:
            rows=db.execute("""SELECT k.id,b.body,b.digest FROM topics t JOIN topic_knowledge tk ON t.id=tk.topic
                JOIN knowledge k ON k.id=tk.knowledge JOIN blobs b ON b.digest=k.digest
                WHERE t.name=? ORDER BY k.id LIMIT ?""",(MEMORY_TOPIC,MAX_MEMORY+1)).fetchall()
        need(len(rows)<=MAX_MEMORY,"memory capacity")
        cache={};out=[]
        for kid,body,h in rows:
            need(type(body) is str and len(body)<=8192 and g.sha(body.encode())==h,"memory digest")
            note=json.loads(body)
            need(type(note) is dict and note.get("schema")==MEMORY_SCHEMA and g.canonical(note)==body,"memory schema")
            task=note["task"]
            if task not in cache:
                _,phase,events,_=ledger.task(ledger_db,task)
                cache[task]=experience(task,events) if phase=="awaiting_review" else None
            # A crash between Waypoint insertion and ledger completion is
            # not evidence. Ignore until the task is durably review-ready.
            if cache[task] is None:
                continue
            need(note in cache[task],"memory provenance")
            out.append(dict(waypoint=kid,sha256=h,pattern=note))
        return out,"loaded" if out else "empty"
    except (ValueError,KeyError,TypeError,OSError,sqlite3.Error):
        return [],"refused"

def rank_transactions(plans,c,baseline,memory):
    need(len(memory)<=MAX_MEMORY,"memory bound")
    scored=[]
    for ops in plans:
        context=comparison_context(c,baseline,ops[0]) if len(ops)==1 else None
        supports=[];disconfirms=[]
        if context:
            for row in memory:
                p=row["pattern"]
                if (p["schema"]!=MEMORY_SCHEMA or p["authority"]!="public-observation-only"
                    or p["source"]==context["source"] or p["inputs"]==context["inputs"]
                    or p["contract"]==g.digest(c) or p["signature"]!=context["signature"]
                    or p["symptoms"]!=context["symptoms"]):
                    continue
                (supports if p["polarity"]=="supports" else disconfirms).append(row["sha256"])
        supports=sorted(set(supports));disconfirms=sorted(set(disconfirms))
        status="conflicted" if supports and disconfirms else "supported" if supports else "disconfirmed" if disconfirms else "unmatched"
        rank=1 if status=="supported" else -1 if status=="disconfirmed" else 0
        scored.append((rank,ops,dict(plan=g.digest([o["id"] for o in ops]),status=status,
                                     supports=supports,disconfirms=disconfirms)))
    # Stable cold order within a rank; contradictory evidence removes the
    # positive preference, and negative evidence never deletes candidates.
    scored.sort(key=lambda x:-x[0])
    return [(ops,receipt) for _,ops,receipt in scored]

def partial_witness(pair,attempts,baseline,bindings):
    """A pair may compete only after both exact singles fail separately.
    Public necessity evidence, not proof of semantic correctness.
    """
    by_id={a["operations"][0]:a for a in attempts if len(a["operations"])==1}
    halves=[]
    for op in pair:
        a=by_id.get(op["id"])
        if not a or a["status"]!="rejected":
            return None
        mask=a["observation"]["mask"]
        if all(mask) or any(old and not new for old,new in zip(baseline["mask"],mask)):
            return None
        improved=[i for i,(old,new) in enumerate(zip(baseline["mask"],mask)) if not old and new]
        halves.append(dict(operation=op["id"],attempt_sha256=g.digest(a),
                           observation_sha256=g.digest(a["observation"]),passed=a["observation"]["passed"],
                           total=a["observation"]["total"],failed_cases=[i for i,ok in enumerate(mask) if not ok],
                           improved_cases=improved))
    left,right=map(lambda h:set(h["improved_cases"]),halves)
    failures={i for i,ok in enumerate(baseline["mask"]) if not ok}
    shared=set(bindings[pair[0]["id"]]["cases"])&set(bindings[pair[1]["id"]]["cases"])
    return dict(halves=halves,combined_partial_coverage=sorted(left|right),
                complementary=bool(left-right and right-left and left|right==failures),
                shared_failed_trace=sorted(shared),individually_failed=True)

def adaptive_next(ranked,attempts,baseline,bindings,budget):
    """Choose the next exact plan under the original global attempt cap.

    Preserve single-file order. For a multi-file pool, balance early singles
    across files; reserve a final attempt for a justified pair. Never infer
    that a partial passed from combined output.
    """
    tried={tuple(a["operations"]) for a in attempts}
    singles=[(p,r) for p,r in ranked if len(p)==1 and tuple(o["id"] for o in p) not in tried]
    pairs=[]
    for p,r in ranked:
        if len(p)!=2 or tuple(o["id"] for o in p) in tried:
            continue
        witness=partial_witness(p,attempts,baseline,bindings)
        if witness:
            pairs.append((p,r,witness))
    pairs.sort(key=lambda x:(-int(x[2]["complementary"]),-len(x[2]["shared_failed_trace"]),
                             -len(x[2]["combined_partial_coverage"])))
    remaining=budget-len(attempts)
    if remaining<=0:
        return None
    if pairs:
        p,r,w=pairs[0]
        # A genuinely coupled fault can fail on both partials with little
        # improvement; a shared executed failure path warrants an early
        # joint hypothesis. Otherwise keep probing singles until the reserve.
        if w["complementary"] or w["shared_failed_trace"] or remaining==1 or not singles:
            return p,r,w
    if singles:
        attempted_paths={}
        for a in attempts:
            if len(a["operations"])==1:
                for p,_ in ranked:
                    if len(p)==1 and p[0]["id"]==a["operations"][0]:
                        path=p[0]["path"];attempted_paths[path]=attempted_paths.get(path,0)+1
                        break
        if len({p[0]["path"] for p,_ in singles})>1 and remaining>=2:
            # Stable evidence order among paths with equal observation counts.
            singles.sort(key=lambda x:attempted_paths.get(x[0][0]["path"],0))
        p,r=singles[0]
        return p,r,None
    if pairs:
        return pairs[0]
    return None

def preflight_plans(root,c,sources,ranked,allowed):
    """Compile exact candidates and deduplicate byte-identical single images.

    No semantic equivalence guesses. Candidate syntax failures are recorded
    as rejected hypotheses; stale snapshots/authority failures still abort.
    A pair containing an excluded half cannot acquire a false partial witness.
    """
    valid=[];excluded=set();seen={};receipts=[]
    for ops,ranking in ranked:
        if len(ops)!=1:
            continue
        op=ops[0]
        try:
            changes=construct(root,c,sources,ops,allowed)
        except SyntaxError:
            excluded.add(op["id"]);receipts.append(dict(operation=op["id"],status="invalid-syntax"))
            continue
        image=g.digest({p:g.sha(s.encode()) for p,s in changes.items()})
        if image in seen:
            excluded.add(op["id"]);receipts.append(dict(operation=op["id"],status="exact-duplicate",
                equivalent_operation=seen[image],postimages_sha256=image))
            continue
        seen[image]=op["id"]
    for ops,ranking in ranked:
        if not any(o["id"] in excluded for o in ops):
            valid.append((ops,ranking))
    return valid,receipts

def test_candidates(root,c,sources,baseline,allowed,image,observer,deadline,paused=lambda:False,controls=(),memory=(),memory_state="disabled"):
    validate_observation(c["public"],baseline)
    need(len(controls)<=3,"control profile bound")
    for control in controls:
        need(control["rows_sha256"]==g.digest(control["rows"]) and 1<=len(control["rows"])<=16,"control drift")
        check_snapshot(root,control["sources"])
    attempts=[]; selected=None; interrupted=False
    ranked=rank_transactions(transactions(allowed),c,baseline,memory)
    bindings={o["id"]:operation_binding(root,c,baseline,o) for o in allowed}
    # Prefer actual executed spans within the existing evidence rank, not
    # instead of validating the candidate. Unobserved alternatives stay in
    # the pool: traces can be incomplete.
    rank_value={"supported":1,"unmatched":0,"conflicted":0,"disconfirmed":-1}
    ranked.sort(key=lambda x:(-rank_value[x[1]["status"]],-sum(bool(bindings[o["id"]]["cases"]) for o in x[0])))
    ranked,preflight=preflight_plans(root,c,sources,ranked,allowed)
    while len(attempts)<c["budget"]:
        nxt=adaptive_next(ranked,attempts,baseline,bindings,c["budget"])
        if nxt is None:
            break
        ops,ranking,partials=nxt
        if paused() or time.monotonic() >= deadline:
            interrupted=True;break
        changes=construct(root,c,sources,ops,allowed)
        obs=observer(root,image,c["public"],sources,changes)
        validate_observation(c["public"],obs)
        improved=obs["passed"]==obs["total"] and obs["passed"]>baseline["passed"]
        receipts=[];preserved=True
        if improved:
            for control in controls:
                # Only changed files in the declared dependency snapshot may
                # be substituted. Never expand candidate write authority.
                affected={p:s for p,s in changes.items() if p in control["sources"]}
                if not affected:
                    receipts.append(dict(contract_sha256=control["contract_sha256"],rows_sha256=control["rows_sha256"],baseline_sha256=control["baseline_sha256"],status="unchanged-declared-source",passed=len(control["rows"]),total=len(control["rows"])))
                    continue
                if paused() or time.monotonic()>=deadline:
                    interrupted=True;preserved=False;break
                control_obs=observer(root,image,control["rows"],control["sources"],affected)
                validate_observation(control["rows"],control_obs)
                good=control_obs["passed"]==control_obs["total"]
                receipts.append(dict(contract_sha256=control["contract_sha256"],rows_sha256=control["rows_sha256"],baseline_sha256=control["baseline_sha256"],status="preserved" if good else "regressed",passed=control_obs["passed"],total=control_obs["total"],observation=control_obs))
                preserved=preserved and good
                if not good:
                    break
        accepted=improved and preserved
        attempts.append(dict(operations=[o["id"] for o in ops],observation=obs,controls=receipts,ranking=ranking,bindings=[bindings[o["id"]] for o in ops],partials=partials,status="public-pass" if accepted else "interrupted" if interrupted else "control-regression" if improved else "rejected"))
        if accepted:
            selected=dict(operations=ops,changes=changes,preimages={p:sources[p] for p in changes},postimages={p:g.sha(s.encode()) for p,s in changes.items()},predicted_public="all public observations pass",rollback="discard disposable changes; installed source unchanged",scope=sorted(changes),production_authorized=False)
            if len(ops)==1:
                selected.update(operation=ops[0],sha256=selected["postimages"][ops[0]["path"]])
            else:
                need(partials is not None and partials["individually_failed"],"unwitnessed pair")
                selected["partial_witnesses"]=partials
            break
        if interrupted:
            break
    check_snapshot(root,sources)
    for control in controls:
        check_snapshot(root,control["sources"])
    return dict(attempts=attempts,selected=selected,preflight=preflight,memory=dict(state=memory_state,records=len(memory),order_sha256=g.digest([r for _,r in ranked]),positive_preferences=sum(r["status"]=="supported" for _,r in ranked),contradictions=sum(r["status"]=="conflicted" for _,r in ranked)),status="public_candidate" if selected else "interrupted" if interrupted else "abstained",reason=("selected" if selected else "interrupted_before_complete" if interrupted else "all_public_pass" if baseline["passed"]==baseline["total"] else "budget_or_no_passing_hypothesis"),controls=[{k:v for k,v in control.items() if k!="rows"} for control in controls])

def search(root,spec,base,image,observer=observe,seconds=75,controls=(),memory=()):
    """Pure plan construction, never writes the source or authorizes delivery."""
    start=time.monotonic()
    c,sources=contract(root,spec,base)
    graph=g.graph(root,list(c["scope"]))
    baseline=observer(root,image,c["public"],sources)
    validate_observation(c["public"],baseline)
    allowed=enumerate_ops(root,c,baseline) if baseline["passed"]<baseline["total"] else []
    result=test_candidates(root,c,sources,baseline,allowed,image,observer,start+seconds,controls=controls,memory=memory,memory_state="loaded" if memory else "disabled")
    return dict(contract=c,sources=sources,graph_sha256=g.digest(graph),graph_scope=graph["scope"],causal=dynamic_scope(root,c,baseline),baseline=baseline,allowed=allowed,**result,attribution="deterministic typed construction; no native proposal",production_authorized=False,elapsed=round(time.monotonic()-start,6))

def installed_specs(root,m):
    """Only manifest-bound public contracts; text is evidence, not authority."""
    files=m["files"];generic="continuance/discovery.json";diagnostic="continuance/public-diagnostic110.json"
    direct=sorted(p for p in files if p!=diagnostic and re.fullmatch(r"continuance/public-[a-z0-9-]+\.json",p))
    need(len(direct)<=4 and (generic in files) != bool(diagnostic in files or direct), "choose generic suite or frozen public files")
    for p in ("continuance_discovery110.py","continuance_probe108.py"):
        need(p in files,"missing manifest-bound discovery dependency")
    docs=[];specs=[]
    if generic in files:
        doc=json.loads((root/generic).read_text());docs.append(doc)
        need(type(doc) is dict and set(doc)=={"format","investigations"} and doc["format"]=="naroth-public-discovery-suite-v1","public suite")
        specs=doc["investigations"]
        need(type(specs) is list and 1<=len(specs)<=4,"investigation count")
    else:
        # Stable order: the filesystem witness first, then the independent
        # pure-API contract. Corrected families abstain and the next is tried.
        if diagnostic in files:
            doc=json.loads((root/diagnostic).read_text());docs.append(doc)
            need(doc.get("format")=="naroth-public-diagnostic-v1" and doc.get("id")==PROFILE
                 and doc.get("entry")==["waypoints.py","index_in_transaction"]
                 and set(doc.get("scope",{}))=={"waypoints.py"}
                 and doc.get("public_probe")=="continuance_public110.py","unrecognized frozen diagnostic")
            specs.append(dict(format=FORMAT,goal="A separate non-UTF8 filename must not prevent indexing valid files.",
                         scope=["waypoints.py"],dependencies=["settings.py"],attempts=4,
                         public=[dict(module="waypoints",api="index_in_transaction",args=[],profile=PROFILE,
                                      expected=dict(control_passed=True,scan_completed=True,fresh_visible=True))]))
        for p in direct:
            doc=json.loads((root/p).read_text());docs.append(doc);specs.append(doc)
    need(1<=len(specs)<=4,"investigation count")
    result=[]
    for spec in specs:
        c,sources=contract(root,spec,m["commit"])
        required=set(sources)
        if any(r.get("profile")==PROFILE for r in c["public"]):
            required.add("continuance_public110.py")
        need(required<=set(files),"unverified source dependency")
        for p,h in sources.items():
            need(files[p]["sha256"]==h,"manifest source drift")
        result.append((spec,c,sources))
    return result,g.digest(docs)

def execute_installed(q,m,verify_manifest):
    """Same installed worker command and durable stage ledger as Continuance108."""
    import autogenesis_ledger104 as l
    import self_develop96 as d
    import topics
    root=Path(__file__).resolve().parent
    specs,freeze=installed_specs(root,m)
    start=time.monotonic();deadline=start+75
    paused=lambda:(q.state/"pause").exists()
    last=None;prior=[];baselines={}
    with (q.state/"development.lock").open("a") as lock,(q.state/"work.lock").open("a") as lease:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(lease,fcntl.LOCK_SH|fcntl.LOCK_NB)
        with l.connect(q.state/"tasks.sqlite") as db:
            for spec0,c,sources in specs:
                if paused() or time.monotonic()>=deadline:
                    return
                policy=g.digest([freeze,g.sha(Path(__file__).read_bytes()),g.sha((root/"continuance_probe108.py").read_bytes())])
                task_spec=dict(format="naroth-dev-task-v1",repo="Reblebro/Naroth",base=m["commit"],target="public-"+g.digest(spec0)[:24],source_sha256=g.digest([c,sources]),policy_sha256=policy,model_sha256=["0"*64],sandbox=q.image,budget_seconds=90,priority=1)
                ident=l.submit(db,task_spec)
                while True:
                    _,phase,ev,chain=l.task(db,ident)
                    if phase in l.TERMINAL:
                        break
                    if paused() or time.monotonic()>=deadline:
                        return
                    check_snapshot(root,sources)
                    attempt=l.begin(db,ident)
                    if attempt is None:
                        break
                    stage,n=attempt
                    if stage=="reproduced":
                        b=observe(root,q.image,c["public"],sources)
                        validate_observation(c["public"],b)
                        result=dict(contract=c,baseline=b,sources=sources,public_freeze=freeze,observed_at=int(time.time()))
                    elif stage=="planned":
                        graph=g.graph(root,list(c["scope"]))
                        result=dict(graph=g.digest(graph),graph_scope=graph["scope"],slice=g.relevant(graph,c["entry"]),causal=dynamic_scope(root,c,ev["reproduced"]["baseline"]),hypotheses=["path text incompatibility","lost sequence order or multiplicity","incorrect comparison","no actionable discrepancy"],evidence=g.digest(ev["reproduced"]))
                    elif stage=="proposed":
                        b=ev["reproduced"]["baseline"]
                        result=dict(operations=enumerate_ops(root,c,b) if b["passed"]<b["total"] else [],attribution="deterministic typed alternatives")
                    elif stage=="tested":
                        # Freeze other public profiles' already healthy
                        # behavior on this same installed parent. No hidden
                        # inputs or independently accepted verdicts are used.
                        controls=[]
                        if ev["proposed"]["operations"]:
                            for _,other,other_sources in specs:
                                key=g.digest(other)
                                if key==g.digest(c):
                                    continue
                                if paused() or time.monotonic()>=deadline-5:
                                    return
                                check_snapshot(root,other_sources)
                                if key not in baselines:
                                    baselines[key]=observe(root,q.image,other["public"],other_sources)
                                control=healthy_control(other,other_sources,baselines[key])
                                if control:
                                    controls.append(control)
                        patterns,memory_state=read_memory(q.state/"waypoints.sqlite",db)
                        result=test_candidates(root,c,sources,ev["reproduced"]["baseline"],ev["proposed"]["operations"],q.image,observe,deadline-5,paused,controls,patterns,memory_state)
                        if result["status"]=="interrupted":
                            return
                    else:
                        topic="Continuance public development";dbpath=q.state/"waypoints.sqlite";topics.create(dbpath,topic)
                        body=g.canonical(dict(task=ident,base=m["commit"],public_freeze=freeze,evidence=g.digest(ev["reproduced"]),alternatives=g.digest(ev["proposed"]),outcome=g.digest(ev["tested"]),verification="public only; not independent acceptance"))
                        result=dict(waypoint=topics.note(dbpath,topic,"test","Experiment "+ident,body),body_sha256=g.sha(body.encode()),causal_waypoints=remember(dbpath,ident,ev))
                    l.finish(db,ident,stage,n,result)
                _,phase,ev,chain=l.task(db,ident)
                if phase!="awaiting_review":
                    return
                baselines[g.digest(c)]=ev["reproduced"]["baseline"]
                last=dict(format="continuance-plan-v1",source=m["commit"],tree=m["tree"],slot=root.name,manifest_sha256=g.sha((root/"manifest.json").read_bytes()),worker_sha256=g.sha((root/"continuance_worker108.py").read_bytes()),discovery_sha256=g.sha(Path(__file__).read_bytes()),public_freeze=freeze,pid=os.getpid(),task=ident,phase=phase,chain=chain,events=ev,prior_tasks=list(prior),elapsed=round(time.monotonic()-start,6),production_authorized=False)
                if ev["tested"]["selected"]:
                    break
                prior.append(ident)
    need(last is not None and verify_manifest()==m,"installed source changed")
    d.atomic(q.out,last)
