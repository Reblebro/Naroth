"""Acorn: owner-supplied Python declaration knowledge, no code execution."""
import argparse
import ast
import hashlib
import inspect
import json
import re
import sys
from pathlib import Path
import topics

TOPIC = "Acorn declaration knowledge"
FORMAT = "acorn-declaration-v1"
SIGNATURE_FORMAT = "acorn-signature-v2"
LIMIT = 65536
EXPANSION_LIMIT = 64
CALL_LIMIT = 128
TYPE_PARAMETER_NODES = tuple(getattr(ast, name) for name in ("TypeVar", "ParamSpec", "TypeVarTuple") if hasattr(ast, name))

def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=True, separators=(",", ":"))

def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def identifier(name):
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,79}", name):
        raise ValueError("invalid identifier")
    return name

def parse(source, mode="exec"):
    if not isinstance(source, str) or len(source.encode("utf-8")) > LIMIT:
        raise ValueError("source limit")
    try:
        return ast.parse(source, mode=mode)
    except (RecursionError,MemoryError):
        raise ValueError("source nesting limit") from None

def declaration(source, function):
    identifier(function)
    tree = parse(source)
    matches = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function]
    if len(matches) != 1:
        raise ValueError("missing or ambiguous declaration")
    node = matches[0]
    args = node.args
    if node.decorator_list or args.vararg or args.kwarg or args.kwonlyargs:
        raise ValueError("unsupported declaration shape")
    names = [a.arg for a in args.posonlyargs + args.args]
    return dict(line=node.lineno, parameters=names, minimum=len(names)-len(args.defaults), maximum=len(names))

def title(module, function, source_sha):
    return f"{module}.{function}@{source_sha}"

def learn(dbpath, module, function, source, provenance):
    identifier(module)
    identifier(function)
    if not isinstance(provenance, str) or not provenance.strip() or len(provenance) > 512:
        raise ValueError("explicit source provenance required")
    info = declaration(source, function)
    return remember(dbpath,module,function,source,provenance,info,FORMAT)

def remember(dbpath,module,function,source,provenance,info,format_id):
    sha = digest(source)
    record = dict(format=format_id, module=module, function=function, source_sha256=sha,
                  provenance=provenance, declaration=info, scope="static declaration only")
    body = canonical(record)
    # Keep the observation and checkpoint in one existing Waypoint transaction.
    with topics.dbopen(dbpath, True) as db:
        db.execute("INSERT OR IGNORE INTO topics(name) VALUES(?)", (TOPIC,))
        tid = topics.name_id(db, TOPIC)
        source_digest = topics.put_blob(db, source)
        # Exact historical revision; no project crawling or mutable pointer.
        key = "acorn:owner-supplied:" + module
        row = db.execute("SELECT id FROM revisions WHERE root=? AND path=? AND digest=? ORDER BY id LIMIT 1",
                         (key, module + ".py", source_digest)).fetchone()
        rid = row[0] if row else db.execute("INSERT INTO revisions(root,path,digest) VALUES(?,?,?)",
                         (key, module + ".py", source_digest)).lastrowid
        db.execute("INSERT OR IGNORE INTO topic_links VALUES(?,?)", (tid, rid))
        note_digest = topics.put_blob(db, body)
        name = title(module, function, sha)
        db.execute("INSERT OR IGNORE INTO knowledge(kind,title,digest) VALUES('finding',?,?)", (name,note_digest))
        kid = db.execute("SELECT id FROM knowledge WHERE kind='finding' AND title=? AND digest=?", (name,note_digest)).fetchone()[0]
        db.execute("INSERT OR IGNORE INTO topic_knowledge VALUES(?,?)", (tid,kid))
        db.execute("INSERT OR IGNORE INTO knowledge_evidence VALUES(?,?)", (kid,rid))
        cp = topics.checkpoint_in_transaction(db, tid, "Observed " + name, "Reuse only with matching source digest.")
    return dict(knowledge=kid, checkpoint=cp, source_sha256=sha)

def inspect_call(dbpath, module, source_sha, expression):
    identifier(module)
    if not isinstance(source_sha, str) or not re.fullmatch(r"[a-f0-9]{64}", source_sha):
        raise ValueError("exact source digest required")
    node = parse(expression, "eval").body
    if (not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute)
        or not isinstance(node.func.value, ast.Name) or node.func.value.id != module
        or node.keywords or any(isinstance(a, ast.Starred) for a in node.args)):
        return dict(status="unsupported_call", source_executed=False)
    function = identifier(node.func.attr)
    count = len(node.args)
    with topics.dbopen(dbpath) as db:
        rows = db.execute("""SELECT k.id,k.digest,b.body FROM topics t
            JOIN topic_knowledge tk ON tk.topic=t.id JOIN knowledge k ON k.id=tk.knowledge
            JOIN blobs b ON b.digest=k.digest WHERE t.name=? AND k.kind='finding' AND k.title=?
            ORDER BY k.id LIMIT 32""", (TOPIC,title(module,function,source_sha))).fetchall()
        for kid, note_sha, body in rows:
            if digest(body) != note_sha:
                continue
            try:
                record = json.loads(body)
                if (record["format"] != FORMAT or record["module"] != module
                    or record["function"] != function or record["source_sha256"] != source_sha):
                    continue
                evidence = db.execute("""SELECT r.id,b.body FROM knowledge_evidence e
                    JOIN revisions r ON r.id=e.revision JOIN blobs b ON b.digest=r.digest
                    WHERE e.knowledge=? AND r.digest=? LIMIT 1""", (kid,source_sha)).fetchone()
                if not evidence or digest(evidence[1]) != source_sha:
                    continue
                actual = declaration(evidence[1], function)
                if actual != record["declaration"]:
                    continue
            except (ValueError, KeyError, TypeError, SyntaxError):
                continue
            match = actual["minimum"] <= count <= actual["maximum"]
            return dict(status="arity_matches_declaration" if match else "arity_mismatch",
                        knowledge=kid, revision=evidence[0], source_sha256=source_sha,
                        supplied=count, minimum=actual["minimum"], maximum=actual["maximum"],
                        source_executed=False)
    return dict(status="unknown", supplied=count, source_executed=False)

def signature(source,function):
    identifier(function)
    tree = parse(source)
    matches = [n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==function]
    if len(matches)!=1 or matches[0].decorator_list:
        raise ValueError("missing, decorated or ambiguous declaration")
    node=matches[0]
    a=node.args
    positional=a.posonlyargs+a.args
    required=len(positional)-len(a.defaults)
    parameters=[]
    for i,arg in enumerate(positional):
        kind="POSITIONAL_ONLY" if i<len(a.posonlyargs) else "POSITIONAL_OR_KEYWORD"
        parameters.append(dict(name=arg.arg,kind=kind,required=i<required))
    if a.vararg:
        parameters.append(dict(name=a.vararg.arg,kind="VAR_POSITIONAL",required=False))
    for arg,default in zip(a.kwonlyargs,a.kw_defaults):
        parameters.append(dict(name=arg.arg,kind="KEYWORD_ONLY",required=default is None))
    if a.kwarg:
        parameters.append(dict(name=a.kwarg.arg,kind="VAR_KEYWORD",required=False))
    return dict(line=node.lineno,parameters=parameters,asynchronous=isinstance(node,ast.AsyncFunctionDef))

def learn_signature(dbpath,module,function,source,provenance):
    identifier(module)
    identifier(function)
    if not isinstance(provenance,str) or not provenance.strip() or len(provenance)>512:
        raise ValueError("explicit source provenance required")
    return remember(dbpath,module,function,source,provenance,signature(source,function),SIGNATURE_FORMAT)

def literal_call_shape(node):
    """Return positional count and keyword names for bounded literal expansions, or None."""
    positional=0
    expanded=0
    for arg in node.args:
        if isinstance(arg,ast.Starred):
            value=arg.value
            if not isinstance(value,(ast.Tuple,ast.List)) or any(isinstance(item,ast.Starred) for item in value.elts):
                return None
            expanded+=len(value.elts)
            if expanded>EXPANSION_LIMIT:
                return None
            positional+=len(value.elts)
        else:
            positional+=1
    keywords=[]
    for keyword in node.keywords:
        if keyword.arg is not None:
            keywords.append(keyword.arg)
        else:
            value=keyword.value
            if not isinstance(value,ast.Dict):
                return None
            local=[]
            seen=set()
            for key in value.keys:
                if key is None or not isinstance(key,ast.Constant) or not isinstance(key.value,str):
                    return None
                expanded+=1
                if expanded>EXPANSION_LIMIT:
                    return None
                if key.value not in seen:
                    seen.add(key.value)
                    local.append(key.value)
            keywords.extend(local)
    return positional,keywords

def verified_signature(db,module,function,source_sha):
    rows=db.execute("""SELECT k.id,k.digest,b.body FROM topics t
        JOIN topic_knowledge tk ON tk.topic=t.id JOIN knowledge k ON k.id=tk.knowledge
        JOIN blobs b ON b.digest=k.digest WHERE t.name=? AND k.kind='finding' AND k.title=?
        ORDER BY k.id LIMIT 32""",(TOPIC,title(module,function,source_sha))).fetchall()
    for kid,note_sha,body in rows:
        if digest(body)!=note_sha:
            continue
        try:
            record=json.loads(body)
            if (record["module"]!=module or record["function"]!=function or record["source_sha256"]!=source_sha
                or record["format"] not in (FORMAT,SIGNATURE_FORMAT)):
                continue
            evidence=db.execute("""SELECT r.id,b.body FROM knowledge_evidence e
                JOIN revisions r ON r.id=e.revision JOIN blobs b ON b.digest=r.digest
                WHERE e.knowledge=? AND r.digest=? AND r.root=? AND r.path=? LIMIT 1""",
                (kid,source_sha,"acorn:owner-supplied:"+module,module+".py")).fetchone()
            if not evidence or digest(evidence[1])!=source_sha:
                continue
            info=signature(evidence[1],function)
            expected=info if record["format"]==SIGNATURE_FORMAT else declaration(evidence[1],function)
            if expected!=record["declaration"]:
                continue
            return kid,evidence[0],info
        except (ValueError,KeyError,TypeError,SyntaxError):
            continue
    return None

def bind_signature(info,positional,keywords):
    params=[]
    for item in info["parameters"]:
        kind=getattr(inspect.Parameter,item["kind"])
        default=inspect.Parameter.empty
        if not item["required"] and kind not in (inspect.Parameter.VAR_POSITIONAL,inspect.Parameter.VAR_KEYWORD):
            default=None
        params.append(inspect.Parameter(item["name"],kind,default=default))
    shape=inspect.Signature(params)
    try:
        bound=shape.bind(*([None]*positional),**{name:None for name in keywords})
    except TypeError as exc:
        return dict(status="binding_mismatch",reason=str(exc))
    return dict(status="binding_matches_declaration",bound_parameters=list(bound.arguments))

def inspect_binding(dbpath,module,source_sha,expression):
    """Check an explicit argument shape against a recorded declaration, never execute it."""
    identifier(module)
    if not isinstance(source_sha,str) or not re.fullmatch(r"[a-f0-9]{64}",source_sha):
        raise ValueError("exact source digest required")
    node=parse(expression,"eval").body
    if (not isinstance(node,ast.Call) or not isinstance(node.func,ast.Attribute)
        or not isinstance(node.func.value,ast.Name) or node.func.value.id!=module):
        return dict(status="unsupported_call",source_executed=False)
    shape_args=literal_call_shape(node)
    if shape_args is None:
        return dict(status="unsupported_call",source_executed=False)
    positional,keywords=shape_args
    function=identifier(node.func.attr)
    if len(keywords)!=len(set(keywords)):
        return dict(status="binding_mismatch",reason="duplicate_keyword",source_executed=False)
    with topics.dbopen(dbpath) as db:
        found=verified_signature(db,module,function,source_sha)
        if not found:
            return dict(status="unknown",source_executed=False)
        kid,revision,info=found
        result=dict(knowledge=kid,revision=revision,source_sha256=source_sha,
                    source_executed=False,asynchronous=info["asynchronous"])
        return dict(result,**bind_signature(info,positional,keywords))

def module_aliases(tree,module):
    aliases={module};nested=set()
    top={id(node) for node in tree.body}
    for node in ast.walk(tree):
        if isinstance(node,ast.Import):
            for alias in node.names:
                if alias.name==module and alias.asname not in (None,module):
                    if id(node) in top:
                        aliases.add(alias.asname)
                    elif alias.asname not in aliases:
                        nested.add(alias.asname)
    return aliases,nested

def enclosing_scope(node,parents):
    current=parents.get(node)
    while current is not None and not isinstance(current,SCOPE_NODES) and not isinstance(current,ast.Module):
        current=parents.get(current)
    return current


def scope_contains_call(scope,call,parents):
    node=call
    while node is not None:
        if node is scope:
            return True
        node=parents.get(node)
    return False


def direct_class_body_call(scope,call,parents):
    node=parents.get(call)
    while node is not None and node is not scope:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.Lambda)):
            return False
        node=parents.get(node)
    return node is scope


def shadow_scope_relevant(scope,call,parents):
    if isinstance(scope,ast.Module):
        return True
    if isinstance(scope,ast.ClassDef):
        return direct_class_body_call(scope,call,parents)
    return scope_contains_call(scope,call,parents)


def name_shadowed(tree,bound,module,call,parents):
    for node in ast.walk(tree):
        shadow=False
        if isinstance(node,ast.Name) and isinstance(node.ctx,(ast.Store,ast.Del)) and node.id==bound:
            shadow=True
        elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and node.name==bound:
            shadow=True
        elif isinstance(node,ast.arg) and node.arg==bound:
            shadow=True
        elif isinstance(node,ast.ExceptHandler) and node.name==bound:
            shadow=True
        elif isinstance(node,ast.Import):
            for alias in node.names:
                name=alias.asname or alias.name.split(".")[0]
                if name==bound and not import_binds_module(alias,module,bound):
                    shadow=True
                    break
        elif isinstance(node,ast.ImportFrom):
            for alias in node.names:
                if (alias.asname or alias.name)==bound:
                    shadow=True
                    break
        elif isinstance(node,ast.MatchAs) and node.name==bound:
            shadow=True
        elif isinstance(node,ast.MatchStar) and node.name==bound:
            shadow=True
        elif isinstance(node,ast.MatchMapping) and node.rest==bound:
            shadow=True
        if shadow:
            scope=enclosing_scope(node,parents)
            if scope is None or shadow_scope_relevant(scope,call,parents):
                return True
    return False

def type_parameter_shadowed(call,bound,parents):
    node=call
    parent=parents.get(call)
    while parent is not None:
        if isinstance(parent,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            for param in getattr(parent,"type_params",()):
                if getattr(param,"name",None)==bound:
                    return True
        elif hasattr(ast,"TypeAlias") and isinstance(parent,ast.TypeAlias):
            for param in getattr(parent,"type_params",()):
                if getattr(param,"name",None)==bound:
                    return True
        node=parent
        parent=parents.get(parent)
    return False

def parent_map(tree):
    parents={}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child]=node
    return parents

def expression_body(call,parents):
    child=call
    node=parents.get(call)
    while node is not None:
        if isinstance(node,ast.Lambda) and child is node.body:
            return True
        if isinstance(node,ast.comprehension):
            generator=parents.get(node)
            first=(isinstance(generator,ast.GeneratorExp) and generator.generators
                   and node is generator.generators[0])
            if isinstance(generator,ast.GeneratorExp) and not (first and child is node.iter):
                return True
        elif isinstance(node,ast.GeneratorExp):
            if child is node.elt:
                return True
        elif isinstance(node,(ast.ListComp,ast.SetComp,ast.DictComp)):
            return True
        child=node
        node=parents.get(node)
    return False

SCOPE_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
FUNCTION_SCOPE_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)


def import_binds_module(alias,module,bound):
    if alias.asname is None:
        return bound==module and (alias.name==module or alias.name.startswith(module+"."))
    return alias.name==module and alias.asname==bound


def scope_target_imports(scope,module,bound):
    found=[]
    def walk(node):
        if node is not scope and isinstance(node,SCOPE_NODES):
            return
        if isinstance(node,ast.Import):
            for alias in node.names:
                if import_binds_module(alias,module,bound):
                    found.append(alias)
            return
        for child in ast.iter_child_nodes(node):
            walk(child)
    for statement in getattr(scope,"body",[]):
        walk(statement)
    return found


def ancestor_scopes(call,parents):
    scopes=[]
    child=call
    node=parents.get(call)
    while node is not None:
        if isinstance(node,SCOPE_NODES):
            body=getattr(node,"body",None)
            direct=isinstance(body,list) and any(child is statement for statement in body)
            scopes.append((node,direct))
        child=node
        node=parents.get(node)
    return scopes


def statement_guarantees_import(statement,bound,module):
    if isinstance(statement,ast.If):
        return (bool(statement.orelse)
                and suite_guarantees_import(statement.body,bound,module)
                and suite_guarantees_import(statement.orelse,bound,module))
    if isinstance(statement,ast.Try):
        return bool(statement.finalbody) and suite_guarantees_import(statement.finalbody,bound,module)
    if isinstance(statement,(ast.With,ast.AsyncWith)):
        return suite_guarantees_import(statement.body,bound,module)
    return False


def suite_guarantees_import(body,bound,module):
    for statement in reversed(body):
        if isinstance(statement,ast.Import):
            if any(import_binds_module(alias,module,bound) for alias in statement.names):
                return True
        elif isinstance(statement,ast.ImportFrom):
            if any(alias.name=="*" for alias in statement.names):
                return False
        elif statement_guarantees_import(statement,bound,module):
            return True
    return False


def scan_suite_import(body,child,bound,module):
    index=None
    for i,statement in enumerate(body):
        if statement is child:
            index=i
            break
    if index is None:
        return None
    for statement in reversed(body[:index]):
        if isinstance(statement,ast.Import):
            for alias in statement.names:
                if import_binds_module(alias,module,bound):
                    return True
        elif isinstance(statement,ast.ImportFrom):
            if any(alias.name=="*" for alias in statement.names):
                return False
        elif statement_guarantees_import(statement,bound,module):
            return True
    return None


def scan_node_suites(node,child,bound,module):
    for attr in ("body","orelse","finalbody"):
        body=getattr(node,attr,None)
        if isinstance(body,list):
            result=scan_suite_import(body,child,bound,module)
            if result is not None:
                return result
    return None


def visible_import_restores(call,bound,module,parents,stop_scope=None,enforce_class_shadow=True):
    scopes=ancestor_scopes(call,parents)
    if stop_scope is None:
        for node,direct in scopes:
            if isinstance(node,FUNCTION_SCOPE_NODES) and direct:
                stop_scope=node
    child=call
    node=parents.get(call)
    seen_scope=False
    while node is not None:
        if isinstance(node,ast.Lambda):
            seen_scope=True
            child=node
            node=parents.get(node)
            continue
        if isinstance(node,ast.ClassDef):
            direct=any(child is statement for statement in node.body)
            if not direct:
                if node is stop_scope:
                    break
                child=node
                node=parents.get(node)
                continue
            if not seen_scope:
                if scope_target_imports(node,module,bound):
                    result=scan_suite_import(node.body,child,bound,module)
                    if result is True:
                        return True
                    if enforce_class_shadow or result is False:
                        return False
                else:
                    result=scan_suite_import(node.body,child,bound,module)
                    if result is not None:
                        return result
            seen_scope=True
            if node is stop_scope:
                break
            child=node
            node=parents.get(node)
            continue
        if isinstance(node,FUNCTION_SCOPE_NODES):
            direct=any(child is statement for statement in node.body)
            if not direct:
                if node is stop_scope:
                    break
                child=node
                node=parents.get(node)
                continue
            result=scan_suite_import(node.body,child,bound,module)
            if result is not None:
                return result
            seen_scope=True
            if node is stop_scope:
                break
            child=node
            node=parents.get(node)
            continue
        if isinstance(node,ast.Module):
            result=scan_suite_import(node.body,child,bound,module)
        else:
            result=scan_node_suites(node,child,bound,module)
        if result is not None:
            return result
        if node is stop_scope:
            break
        child=node
        node=parents.get(node)
    return False


def local_target_import_shadowed(call,bound,module,parents):
    scopes=ancestor_scopes(call,parents)
    nested_scope=False
    for node,direct in scopes:
        if isinstance(node,ast.Lambda):
            nested_scope=True
            continue
        if isinstance(node,ast.ClassDef):
            if not direct or nested_scope:
                nested_scope=True
                continue
            if scope_target_imports(node,module,bound):
                if visible_import_restores(call,bound,module,parents,stop_scope=node,enforce_class_shadow=True):
                    return False
                return True
            nested_scope=True
            continue
        if not direct:
            continue
        if scope_target_imports(node,module,bound):
            if visible_import_restores(call,bound,module,parents,stop_scope=node,enforce_class_shadow=False):
                return False
            return True
        nested_scope=True
    return False

def deferred_boundary(call,parents):
    child=call
    node=parents.get(call)
    while node is not None:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
            if any(child is statement for statement in node.body):
                return node
        elif isinstance(node,ast.Lambda) and child is node.body:
            return node
        elif isinstance(node,ast.GeneratorExp):
            if child is node.elt:
                return node
        elif isinstance(node,ast.comprehension):
            generator=parents.get(node)
            first=isinstance(generator,ast.GeneratorExp) and generator.generators and node is generator.generators[0]
            if isinstance(generator,ast.GeneratorExp) and not (first and child is node.iter):
                return generator
        child=node
        node=parents.get(node)
    return None

def wildcard_shadowed(tree,bound,module,call,parents):
    """Return True when a wildcard import can rebind bound before the call."""
    top={id(node) for node in tree.body}
    events=[]
    for node in tree.body:
        if isinstance(node,ast.Import):
            for alias in node.names:
                if import_binds_module(alias,module,bound):
                    events.append((node.lineno,node.col_offset,1))
        elif isinstance(node,ast.ImportFrom) and any(alias.name=="*" for alias in node.names):
            events.append((node.lineno,node.col_offset,0))
    for node in ast.walk(tree):
        if (isinstance(node,ast.ImportFrom) and id(node) not in top
            and any(alias.name=="*" for alias in node.names)):
            return True
    if expression_body(call,parents) and any(kind==0 for _,_,kind in events):
        return True
    if visible_import_restores(call,bound,module,parents):
        return False
    events.sort()
    boundary=deferred_boundary(call,parents)
    if boundary is not None:
        point=(boundary.lineno,boundary.col_offset)
        if any(kind==0 and (line,col)>point for line,col,kind in events):
            return True
        before=[event for event in events if event[:2]<point]
    else:
        point=(call.lineno,call.col_offset)
        before=[event for event in events if event[:2]<point]
    return bool(before) and before[-1][2]==0

def inspect_calls(dbpath,module,source_sha,caller_source):
    """Audit direct calls in supplied source against recorded declarations, never execute it."""
    identifier(module)
    if not isinstance(source_sha,str) or not re.fullmatch(r"[a-f0-9]{64}",source_sha):
        raise ValueError("exact source digest required")
    tree=parse(caller_source)
    aliases,nested=module_aliases(tree,module)
    matches=[node for node in ast.walk(tree) if isinstance(node,ast.Call)
             and isinstance(node.func,ast.Attribute) and isinstance(node.func.value,ast.Name)
             and node.func.value.id in aliases|nested]
    matches.sort(key=lambda node:(node.lineno,node.col_offset))
    if matches:
        if any(node.func.value.id in nested for node in matches):
            return dict(status="unsupported_source",reason="module alias must be top-level",source_executed=False)
        parents=parent_map(tree)
        for node in matches:
            bound=node.func.value.id
            if (name_shadowed(tree,bound,module,node,parents)
                or type_parameter_shadowed(node,bound,parents)
                or local_target_import_shadowed(node,bound,module,parents)
                or wildcard_shadowed(tree,bound,module,node,parents)):
                reason="module name shadowed" if bound==module else "module alias shadowed"
                return dict(status="unsupported_source",reason=reason,source_executed=False)
    if len(matches)>CALL_LIMIT:
        return dict(status="unsupported_source",reason="call limit",source_executed=False)
    results=[]
    with topics.dbopen(dbpath) as db:
        cache={}
        for node in matches:
            function=identifier(node.func.attr)
            entry=dict(line=node.lineno,column=node.col_offset,function=function)
            shape_args=literal_call_shape(node)
            if shape_args is None:
                results.append(dict(entry,status="unsupported_call",source_executed=False))
                continue
            positional,keywords=shape_args
            if len(keywords)!=len(set(keywords)):
                results.append(dict(entry,status="binding_mismatch",reason="duplicate_keyword",source_executed=False))
                continue
            if function not in cache:
                cache[function]=verified_signature(db,module,function,source_sha)
            found=cache[function]
            if not found:
                results.append(dict(entry,status="unknown",source_executed=False))
                continue
            kid,revision,info=found
            result=dict(entry,knowledge=kid,revision=revision,source_executed=False,
                        asynchronous=info["asynchronous"])
            results.append(dict(result,**bind_signature(info,positional,keywords)))
    return dict(status="checked",module=module,source_sha256=source_sha,
                calls=results,matched_calls=len(results),source_executed=False)

def read_source(path):
    with Path(path).open("rb") as f:
        raw = f.read(LIMIT+1)
    if len(raw)>LIMIT:
        raise ValueError("source limit")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("source must be valid UTF-8") from None

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("learn")
    for key in ("module", "function", "provenance"):
        add.add_argument("--"+key, required=True)
    add.add_argument("--source", type=Path, required=True)
    study=sub.add_parser("learn-signature")
    for key in ("module","function","provenance"):
        study.add_argument("--"+key,required=True)
    study.add_argument("--source",type=Path,required=True)
    for command in ("inspect","inspect-binding"):
        check=sub.add_parser(command)
        for key in ("module","sha","expression"):
            check.add_argument("--"+key,required=True)
    calls=sub.add_parser("inspect-calls")
    for key in ("module","sha"):
        calls.add_argument("--"+key,required=True)
    calls.add_argument("--source",type=Path,required=True)
    args = parser.parse_args()
    if args.command in ("learn","learn-signature"):
        method=learn if args.command=="learn" else learn_signature
        result=method(args.db,args.module,args.function,read_source(args.source),args.provenance)
    elif args.command=="inspect-calls":
        result=inspect_calls(args.db,args.module,args.sha,read_source(args.source))
    else:
        method=inspect_call if args.command=="inspect" else inspect_binding
        result=method(args.db,args.module,args.sha,args.expression)
    print(canonical(result))

if __name__ == "__main__":
    try:
        main()
    except (ValueError,SyntaxError,OSError) as exc:
        print(f"acorn error: {exc}",file=sys.stderr)
        raise SystemExit(2)
