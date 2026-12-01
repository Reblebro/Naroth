"""Bounded public-observation adapter for Continuance. Review only.

Reuses Genesis exact byte-span edits; candidate source runs only via Forge.
An external frozen contract is required by the installed entrypoint. Public
passing observations are not independent verification or permission to activate.
"""
import ast, copy, re, shutil, symtable, tempfile, time
from pathlib import Path
import genesis_cogs105 as g
import genesis_edits105 as e

FORMAT = "naroth-public-discovery-v1"
EDITABLE = frozenset({"waypoints.py", "topics.py", "project_structure.py", "task_memory.py"})
READABLE = EDITABLE | {"settings.py"}
KINDS = ("sequence-order", "comparison")
COMPARE = (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)
MAX_OPS = 32
MAX_PLANS = 64
need = g.need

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
        need(type(row) is dict and set(row) == {"module", "api", "args", "expected"}, "observation schema")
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
        if sum(isinstance(n, (ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda)) for n in ast.walk(f)) != 1:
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

def enumerate_ops(root, c, baseline):
    rows = c["public"]
    need(len(baseline["mask"]) == len(rows), "baseline size")
    failing = {(r["module"] + ".py", r["api"]) for r, ok in zip(rows,baseline["mask"]) if not ok}
    out = []
    for path in sorted(c["scope"]):
        source = g.read(root,path).decode()
        for f, module, local in lexical_roots(source,path):
            if (path,f.name) not in failing:
                continue
            # Ordered traversal keeps construction reproducible. A unique-token
            # materialization before a later consumer may erase multiplicity.
            # Competing alternatives keep the original input or list materialization.
            for n in ast.walk(f):
                if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id == "list" and len(n.args) == 1 and not n.keywords:
                    a = n.args[0]
                    if (isinstance(a,ast.Call) and isinstance(a.func,ast.Attribute)
                        and isinstance(a.func.value,ast.Name) and a.func.value.id == "dict" and a.func.attr == "fromkeys"
                        and len(a.args) == 1 and not a.keywords and all(builtin_unshadowed(k,module,local) for k in ("list","dict"))):
                        for replacement in ("list(" + ast.unparse(a.args[0]) + ")", ast.unparse(a.args[0])):
                            out.append(e.operation(path,source,n,replacement,"sequence-order"))
            # Comparisons are hypotheses, not inferred truth. Do not alter
            # nested lexical bindings or generate arbitrary code.
            for n in ast.walk(f):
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
    # Single edits first, then bounded pairs in distinct files. No partial
    # application to source; the judge must independently test both halves.
    need(len(ops) <= MAX_OPS, "operation bound")
    out = [[o] for o in ops]
    for i,a in enumerate(ops):
        for b in ops[i+1:]:
            if len(out) >= MAX_PLANS:
                return out
            if a["path"] != b["path"]:
                out.append([a,b])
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
        shutil.copyfile(Path(__file__).resolve().parent/"continuance_probe108.py",checks/"probe.py")
        (checks/"cases.json").write_text(g.canonical([{k:v for k,v in r.items() if k!="expected"} for r in rows]))
        r=d.sandbox(work,checks,"regression",image,timeout=15); x=r.get("receipt")
        need(r["status"]=="passed" and type(x) is dict and set(x)=={"suite","tests","passed","observed"}, "observer infrastructure")
        need(type(x["observed"]) is list and len(x["observed"])==len(rows),"observation size")
        mask=[g.canonical(a)==g.canonical(b["expected"]) for a,b in zip(x["observed"],rows)]
        check_snapshot(root,sources)
        return dict(mask=mask,passed=sum(mask),total=len(rows),observed=x["observed"],sources={p:g.sha((work/p).read_bytes()) for p in sources},inputs=g.digest(rows),seconds=r["seconds"],image=image)

def search(root,spec,base,image,observer=observe,seconds=75):
    """Pure plan construction, never writes the source or authorizes delivery."""
    start=time.monotonic()
    c,sources=contract(root,spec,base)
    graph=g.graph(root,list(c["scope"]))
    baseline=observer(root,image,c["public"],sources)
    need(baseline["total"]==len(c["public"]) and len(baseline["mask"])==baseline["total"] and baseline["passed"]==sum(baseline["mask"]),"baseline receipt")
    allowed=enumerate_ops(root,c,baseline) if baseline["passed"]<baseline["total"] else []
    attempts=[]; selected=None
    for ops in transactions(allowed)[:c["budget"]]:
        # Each Forge call is independently bounded; caller must reserve enough.
        if time.monotonic()-start >= seconds:
            break
        changes=construct(root,c,sources,ops,allowed)
        obs=observer(root,image,c["public"],sources,changes)
        need(obs["total"]==baseline["total"] and len(obs["mask"])==obs["total"] and obs["passed"]==sum(obs["mask"]),"candidate receipt")
        improved=obs["passed"]==obs["total"] and obs["passed"]>baseline["passed"]
        attempts.append(dict(operations=[o["id"] for o in ops],observation=obs,status="public-pass" if improved else "rejected"))
        if improved:
            selected=dict(operations=ops,changes=changes,preimages={p:sources[p] for p in changes},postimages={p:g.sha(s.encode()) for p,s in changes.items()},predicted_public="all public observations pass",rollback="discard disposable changes; installed source unchanged",scope=sorted(changes),production_authorized=False)
            if len(ops)==1:
                selected.update(operation=ops[0],sha256=selected["postimages"][ops[0]["path"]])
            break
    check_snapshot(root,sources)
    return dict(contract=c,sources=sources,graph_sha256=g.digest(graph),graph_scope=graph["scope"],baseline=baseline,allowed=allowed,attempts=attempts,selected=selected,status="public_candidate" if selected else "abstained",attribution="deterministic typed construction; no native proposal",production_authorized=False,elapsed=round(time.monotonic()-start,6))
