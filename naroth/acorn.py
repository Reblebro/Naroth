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


TRY_NODES = tuple(getattr(ast,name) for name in ("Try","TryStar") if hasattr(ast,name))
LOOP_NODES = (ast.For,ast.AsyncFor,ast.While)


def pattern_irrefutable(pattern):
    if isinstance(pattern,ast.MatchAs):
        return pattern.pattern is None or pattern_irrefutable(pattern.pattern)
    if isinstance(pattern,ast.MatchOr):
        return any(pattern_irrefutable(item) for item in pattern.patterns)
    return False


def match_exhaustive(statement):
    return any(case.guard is None and pattern_irrefutable(case.pattern) for case in statement.cases)


def suite_contains_break(body):
    def walk(node):
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda)):
            return False
        if isinstance(node,ast.Break):
            return True
        if isinstance(node,LOOP_NODES):
            return False
        return any(walk(child) for child in ast.iter_child_nodes(node))
    return any(walk(statement) for statement in body)


def try_guarantees_import(statement,bound,module):
    if getattr(statement,"finalbody",None) and suite_guarantees_import(statement.finalbody,bound,module):
        return True
    normal=suite_guarantees_import(statement.body,bound,module)
    if statement.orelse:
        normal=normal and suite_guarantees_import(statement.orelse,bound,module)
    if statement.handlers:
        return normal and all(suite_guarantees_import(handler.body,bound,module)
                             for handler in statement.handlers)
    return normal


def statement_guarantees_import(statement,bound,module):
    if isinstance(statement,ast.If):
        return (bool(statement.orelse)
                and suite_guarantees_import(statement.body,bound,module)
                and suite_guarantees_import(statement.orelse,bound,module))
    if TRY_NODES and isinstance(statement,TRY_NODES):
        return try_guarantees_import(statement,bound,module)
    if isinstance(statement,(ast.With,ast.AsyncWith)):
        return suite_guarantees_import(statement.body,bound,module)
    if isinstance(statement,LOOP_NODES):
        return (bool(statement.orelse)
                and not suite_contains_break(statement.body)
                and suite_guarantees_import(statement.body,bound,module)
                and suite_guarantees_import(statement.orelse,bound,module))
    if isinstance(statement,ast.Match):
        return (bool(statement.cases)
                and match_exhaustive(statement)
                and all(suite_guarantees_import(case.body,bound,module) for case in statement.cases))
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

DEFAULT_STATE=frozenset({"default"})
BOUND_STATE=frozenset({"bound"})
UNBOUND_STATE=frozenset({"unbound"})
OTHER_STATE=frozenset({"other"})


def join_binding_states(states):
    merged=set(); found=False
    for state in states:
        if state is None:
            continue
        found=True
        merged.update(state)
    if not found:
        return None
    return frozenset(merged)


def contains_target_import(node,bound,module):
    if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda)):
        return False
    if isinstance(node,ast.Import):
        return any(import_binds_module(alias,module,bound) for alias in node.names)
    if isinstance(node,ast.ImportFrom):
        return False
    return any(contains_target_import(child,bound,module) for child in ast.iter_child_nodes(node))


def binding_flow_statement(statement,state,bound,module):
    if state is None:
        return None
    if isinstance(statement,ast.Import):
        current=state
        for alias in statement.names:
            name=alias.asname or alias.name.split(".")[0]
            if name!=bound:
                continue
            current=BOUND_STATE if import_binds_module(alias,module,bound) else OTHER_STATE
        return current
    if isinstance(statement,ast.ImportFrom):
        if any(alias.name=="*" for alias in statement.names):
            return OTHER_STATE
        if any((alias.asname or alias.name)==bound for alias in statement.names):
            return OTHER_STATE
        return state
    if isinstance(statement,(ast.Break,ast.Continue)):
        return None
    if isinstance(statement,ast.If):
        body=binding_flow_suite(statement.body,state,bound,module)
        other=binding_flow_suite(statement.orelse,state,bound,module) if statement.orelse else state
        return join_binding_states([body,other])
    if TRY_NODES and isinstance(statement,TRY_NODES):
        return binding_flow_try(statement,state,bound,module)
    if isinstance(statement,(ast.With,ast.AsyncWith)):
        return binding_flow_suite(statement.body,state,bound,module)
    if isinstance(statement,LOOP_NODES):
        body=binding_flow_suite(statement.body,state,bound,module)
        loop_exit=join_binding_states([state,body])
        exit_state=binding_flow_suite(statement.orelse,loop_exit,bound,module) if statement.orelse else loop_exit
        if suite_contains_break(statement.body):
            exit_state=join_binding_states([exit_state,reachable_binding_states(statement.body,state,bound,module)])
        return exit_state
    if isinstance(statement,ast.Match):
        exits=[binding_flow_suite(case.body,state,bound,module) for case in statement.cases]
        if not match_exhaustive(statement):
            exits.append(state)
        return join_binding_states(exits)
    if isinstance(statement,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda)):
        return state
    return state


def binding_flow_suite(body,state,bound,module):
    current=state
    for statement in body:
        if current is None:
            return None
        current=binding_flow_statement(statement,current,bound,module)
    return current


def binding_flow_try(statement,state,bound,module):
    body_exit=binding_flow_suite(statement.body,state,bound,module)
    orelse_exit=body_exit
    if statement.orelse and body_exit is not None:
        orelse_exit=binding_flow_suite(statement.orelse,body_exit,bound,module)
    normal_exit=orelse_exit if statement.orelse else body_exit
    try_states=reachable_binding_states(statement.body,state,bound,module)
    handler_entry=join_binding_states([state,try_states]) or state
    handler_exits=[binding_flow_suite(handler.body,handler_entry,bound,module)
                   for handler in statement.handlers]
    pre_final=join_binding_states([normal_exit]+handler_exits)
    if statement.finalbody:
        final_entry=join_binding_states([state,try_states,pre_final]+handler_exits) or state
        return binding_flow_suite(statement.finalbody,final_entry,bound,module)
    return pre_final


def reachable_binding_states(body,state,bound,module):
    if state is None:
        return frozenset()
    found=set(state)
    current=state
    for statement in body:
        if current is None:
            break
        found.update(reachable_binding_statement(statement,current,bound,module))
        current=binding_flow_statement(statement,current,bound,module)
        if current is not None:
            found.update(current)
    return frozenset(found)


def reachable_binding_statement(statement,state,bound,module):
    if state is None:
        return frozenset()
    found=set(state)
    if isinstance(statement,ast.If):
        found.update(reachable_binding_states(statement.body,state,bound,module))
        if statement.orelse:
            found.update(reachable_binding_states(statement.orelse,state,bound,module))
    elif TRY_NODES and isinstance(statement,TRY_NODES):
        try_states=reachable_binding_states(statement.body,state,bound,module)
        found.update(try_states)
        handler_entry=join_binding_states([state,try_states]) or state
        for handler in statement.handlers:
            found.update(reachable_binding_states(handler.body,handler_entry,bound,module))
        body_exit=binding_flow_suite(statement.body,state,bound,module)
        if statement.orelse and body_exit is not None:
            found.update(reachable_binding_states(statement.orelse,body_exit,bound,module))
        if statement.finalbody:
            final_entry=join_binding_states([state,try_states,body_exit]) or state
            found.update(reachable_binding_states(statement.finalbody,final_entry,bound,module))
    elif isinstance(statement,(ast.With,ast.AsyncWith)):
        found.update(reachable_binding_states(statement.body,state,bound,module))
    elif isinstance(statement,LOOP_NODES):
        found.update(reachable_binding_states(statement.body,state,bound,module))
        if statement.orelse:
            found.update(reachable_binding_states(statement.orelse,state,bound,module))
    elif isinstance(statement,ast.Match):
        for case in statement.cases:
            found.update(reachable_binding_states(case.body,state,bound,module))
    return frozenset(found)


def suite_flow_at_call(body,state,saw,ancestors,bound,module,call):
    for statement in body:
        if id(statement) in ancestors:
            return statement_flow_at_call(statement,call,state,saw,ancestors,bound,module)
        state=binding_flow_statement(statement,state,bound,module)
        if contains_target_import(statement,bound,module):
            saw=True
        if state is None:
            return None
    return None


def statement_flow_at_call(statement,call,state,saw,ancestors,bound,module):
    if not isinstance(statement,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
        if contains_target_import(statement,bound,module):
            saw=True
    if isinstance(statement,ast.If):
        if id(statement.test) in ancestors:
            return state,saw
        if any(id(item) in ancestors for item in statement.body):
            return suite_flow_at_call(statement.body,state,saw,ancestors,bound,module,call)
        if statement.orelse and any(id(item) in ancestors for item in statement.orelse):
            return suite_flow_at_call(statement.orelse,state,saw,ancestors,bound,module,call)
        return state,saw
    if TRY_NODES and isinstance(statement,TRY_NODES):
        if any(id(item) in ancestors for item in statement.body):
            return suite_flow_at_call(statement.body,state,saw,ancestors,bound,module,call)
        try_states=reachable_binding_states(statement.body,state,bound,module)
        try_saw=saw or any(contains_target_import(item,bound,module) for item in statement.body)
        for handler in statement.handlers:
            if id(handler) in ancestors:
                handler_entry=join_binding_states([state,try_states]) or state
                if any(id(item) in ancestors for item in handler.body):
                    return suite_flow_at_call(handler.body,handler_entry,try_saw,ancestors,bound,module,call)
                return handler_entry,try_saw
        if statement.orelse and any(id(item) in ancestors for item in statement.orelse):
            body_exit=binding_flow_suite(statement.body,state,bound,module)
            if body_exit is None:
                body_exit=state
            return suite_flow_at_call(statement.orelse,body_exit,try_saw,ancestors,bound,module,call)
        if statement.finalbody and any(id(item) in ancestors for item in statement.finalbody):
            final_states=set(try_states)|set(state)
            body_exit=binding_flow_suite(statement.body,state,bound,module)
            if body_exit is not None:
                final_states.update(body_exit)
            if statement.orelse and body_exit is not None:
                orelse_exit=binding_flow_suite(statement.orelse,body_exit,bound,module)
                if orelse_exit is not None:
                    final_states.update(orelse_exit)
            handler_entry=join_binding_states([state,try_states]) or state
            final_saw=try_saw
            for handler in statement.handlers:
                handler_exit=binding_flow_suite(handler.body,handler_entry,bound,module)
                if handler_exit is not None:
                    final_states.update(handler_exit)
                if any(contains_target_import(item,bound,module) for item in handler.body):
                    final_saw=True
            if statement.orelse and any(contains_target_import(item,bound,module) for item in statement.orelse):
                final_saw=True
            return suite_flow_at_call(statement.finalbody,frozenset(final_states),final_saw,
                                      ancestors,bound,module,call)
        return state,try_saw
    if isinstance(statement,(ast.For,ast.AsyncFor)):
        if id(statement.iter) in ancestors:
            return state,saw
        if any(id(item) in ancestors for item in statement.body):
            return suite_flow_at_call(statement.body,state,saw,ancestors,bound,module,call)
        if statement.orelse and any(id(item) in ancestors for item in statement.orelse):
            body_exit=binding_flow_suite(statement.body,state,bound,module)
            loop_entry=join_binding_states([state,body_exit]) or state
            loop_saw=saw or any(contains_target_import(item,bound,module) for item in statement.body)
            return suite_flow_at_call(statement.orelse,loop_entry,loop_saw,ancestors,bound,module,call)
        return state,saw
    if isinstance(statement,ast.While):
        if id(statement.test) in ancestors:
            return state,saw
        if any(id(item) in ancestors for item in statement.body):
            return suite_flow_at_call(statement.body,state,saw,ancestors,bound,module,call)
        if statement.orelse and any(id(item) in ancestors for item in statement.orelse):
            body_exit=binding_flow_suite(statement.body,state,bound,module)
            loop_entry=join_binding_states([state,body_exit]) or state
            loop_saw=saw or any(contains_target_import(item,bound,module) for item in statement.body)
            return suite_flow_at_call(statement.orelse,loop_entry,loop_saw,ancestors,bound,module,call)
        return state,saw
    if isinstance(statement,(ast.With,ast.AsyncWith)):
        if any(id(item) in ancestors for item in statement.items):
            return state,saw
        if any(id(item) in ancestors for item in statement.body):
            return suite_flow_at_call(statement.body,state,saw,ancestors,bound,module,call)
        return state,saw
    if isinstance(statement,ast.Match):
        if id(statement.subject) in ancestors:
            return state,saw
        for case in statement.cases:
            if id(case) in ancestors:
                if case.guard is not None and id(case.guard) in ancestors:
                    return state,saw
                if any(id(item) in ancestors for item in case.body):
                    return suite_flow_at_call(case.body,state,saw,ancestors,bound,module,call)
                return state,saw
        return state,saw
    if isinstance(statement,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
        return state,saw
    return state,saw


def flow_state_at_call(scope,call,bound,module,parents,initial):
    body=getattr(scope,"body",None)
    if not isinstance(body,list):
        return None
    ancestors=set()
    node=call
    while node is not None:
        ancestors.add(id(node))
        node=parents.get(node)
    return suite_flow_at_call(body,initial,False,ancestors,bound,module,call)


def module_binding_shadowed(tree,call,bound,module,parents):
    result=flow_state_at_call(tree,call,bound,module,parents,DEFAULT_STATE)
    if result is None:
        return True
    state,saw=result
    if state==BOUND_STATE:
        return False
    if state==DEFAULT_STATE and not saw:
        return False
    return True


def local_target_import_restores(call,bound,module,parents):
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
                return visible_import_restores(call,bound,module,parents,stop_scope=node,enforce_class_shadow=True)
            nested_scope=True
            continue
        if not direct:
            continue
        if scope_target_imports(node,module,bound):
            return visible_import_restores(call,bound,module,parents,stop_scope=node,enforce_class_shadow=False)
        nested_scope=True
    return False


def scope_has_global_name(scope,bound):
    def walk(node):
        if isinstance(node,ast.Global) and bound in node.names:
            return True
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda)):
            return False
        return any(walk(child) for child in ast.iter_child_nodes(node))
    return any(walk(statement) for statement in getattr(scope,"body",[]))


def scope_rebinds_name(scope,bound,module):
    found=False
    def walk(node):
        nonlocal found
        if found:
            return
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            if node.name==bound:
                found=True
            return
        if isinstance(node,ast.Lambda):
            return
        if isinstance(node,ast.Name) and isinstance(node.ctx,(ast.Store,ast.Del)) and node.id==bound:
            found=True
            return
        if isinstance(node,ast.Import):
            for alias in node.names:
                name=alias.asname or alias.name.split(".")[0]
                if name==bound and not import_binds_module(alias,module,bound):
                    found=True
                    return
        elif isinstance(node,ast.ImportFrom):
            for alias in node.names:
                if (alias.asname or alias.name)==bound:
                    found=True
                    return
        elif isinstance(node,ast.ExceptHandler) and node.name==bound:
            found=True
            return
        elif isinstance(node,ast.MatchAs) and node.name==bound:
            found=True
            return
        elif isinstance(node,ast.MatchStar) and node.name==bound:
            found=True
            return
        elif isinstance(node,ast.MatchMapping) and node.rest==bound:
            found=True
            return
        for child in ast.iter_child_nodes(node):
            walk(child)
    for statement in getattr(scope,"body",[]):
        walk(statement)
    return found


def node_inside(node,ancestor,parents):
    current=node
    while current is not None:
        if current is ancestor:
            return True
        current=parents.get(current)
    return False


def enclosing_function_ancestor(node,parents):
    current=parents.get(node)
    while current is not None:
        if isinstance(current,(ast.FunctionDef,ast.AsyncFunctionDef)):
            return current
        current=parents.get(current)
    return None


def calls_in_function_body(function_node,parents):
    found=[]
    def walk(node):
        if node is not function_node and isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda)):
            return
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Name):
            found.append(node)
        for child in ast.iter_child_nodes(node):
            walk(child)
    for statement in getattr(function_node,"body",[]):
        walk(statement)
    return found


def functions_named(tree,name):
    return [node for node in ast.walk(tree)
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name==name]


def functions_called_before_target(tree,call,parents):
    call_scope=enclosing_scope(call,parents)
    call_position=(call.lineno,call.col_offset)
    target_function=enclosing_function_ancestor(call,parents)
    called=set()
    queue=[]

    def mark_name(name):
        for candidate in functions_named(tree,name):
            if id(candidate) not in called:
                called.add(id(candidate))
                queue.append(candidate)

    for invocation in ast.walk(tree):
        if not isinstance(invocation,ast.Call) or not isinstance(invocation.func,ast.Name):
            continue
        inv_scope=enclosing_scope(invocation,parents)
        inv_position=(invocation.lineno,invocation.col_offset)
        before=False
        if inv_scope is call_scope:
            before=inv_position<call_position
        elif isinstance(inv_scope,ast.Module):
            if isinstance(call_scope,ast.Module):
                before=inv_position<call_position
            elif target_function is not None:
                module_calls=[candidate for candidate in ast.walk(inv_scope)
                              if isinstance(candidate,ast.Call) and isinstance(candidate.func,ast.Name)
                              and candidate.func.id==target_function.name
                              and enclosing_scope(candidate,parents) is inv_scope]
                before=(not module_calls
                        or any((candidate.lineno,candidate.col_offset)>inv_position for candidate in module_calls))
        if before:
            mark_name(invocation.func.id)

    while queue:
        function_node=queue.pop()
        is_target=node_inside(call,function_node,parents)
        for invocation in calls_in_function_body(function_node,parents):
            if is_target and (invocation.lineno,invocation.col_offset)>call_position:
                continue
            if node_inside(invocation,function_node,parents) and invocation is call:
                continue
            mark_name(invocation.func.id)
    return called


def global_rebind_shadowed(tree,call,bound,module,parents):
    call_scope=enclosing_scope(call,parents)
    call_position=(call.lineno,call.col_offset)
    called_before=functions_called_before_target(tree,call,parents)
    for scope in ast.walk(tree):
        if not isinstance(scope,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            continue
        if not scope_has_global_name(scope,bound):
            continue
        if not scope_rebinds_name(scope,bound,module):
            continue
        if isinstance(scope,ast.ClassDef):
            if node_inside(call,scope,parents):
                return True
            if enclosing_scope(scope,parents) is call_scope and (scope.lineno,scope.col_offset)<call_position:
                return True
            continue
        if id(scope) in called_before:
            return True
    return False

def dotted_callee(node):
    if isinstance(node,ast.Name):
        return node.id
    if isinstance(node,ast.Attribute):
        base=dotted_callee(node.value)
        return base+"."+node.attr if base else None
    return None


def callable_names_in_file(tree):
    names=set()
    for node in ast.walk(tree):
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node,ast.ImportFrom):
            for alias in node.names:
                if alias.name!="*":
                    names.add(alias.asname or alias.name)
        elif isinstance(node,ast.Assign) and isinstance(node.value,ast.Lambda):
            for target in node.targets:
                if isinstance(target,ast.Name):
                    names.add(target.id)
    changed=True
    while changed:
        changed=False
        for node in ast.walk(tree):
            if isinstance(node,ast.Assign):
                targets=node.targets
                value=node.value
            elif isinstance(node,(ast.AnnAssign,ast.NamedExpr)):
                targets=[node.target]
                value=node.value
            else:
                continue
            if value is None:
                continue
            if looks_like_function(value,names):
                for target in targets:
                    if isinstance(target,ast.Name) and target.id not in names:
                        names.add(target.id)
                        changed=True
    return names


def looks_like_function(node,names):
    if isinstance(node,ast.Lambda):
        return True
    if isinstance(node,ast.Name):
        return node.id in names
    if isinstance(node,ast.Attribute):
        return True
    if (isinstance(node,ast.Call) and node.args
        and (dotted_callee(node.func) or "").split(".")[-1] in ("staticmethod","classmethod")):
        return looks_like_function(node.args[0],names)
    return False


def container_stores_function(node,names):
    items=[]
    if isinstance(node,ast.Dict):
        items=list(node.keys)+list(node.values)
    elif isinstance(node,(ast.List,ast.Set,ast.Tuple)):
        items=list(node.elts)
    elif isinstance(node,(ast.ListComp,ast.SetComp,ast.GeneratorExp)):
        items=[node.elt]
        for generator in node.generators:
            items.append(generator.iter)
            items.extend(generator.ifs)
    elif isinstance(node,ast.DictComp):
        items=[node.key,node.value]
        for generator in node.generators:
            items.append(generator.iter)
            items.extend(generator.ifs)
    else:
        return False
    for item in items:
        if item is None:
            continue
        if looks_like_function(item,names) or container_stores_function(item,names):
            return True
    return False


def call_passes_function(node,names):
    for arg in node.args:
        value=arg.value if isinstance(arg,ast.Starred) else arg
        if looks_like_function(value,names) or container_stores_function(value,names):
            return True
    for keyword in node.keywords:
        if looks_like_function(keyword.value,names) or container_stores_function(keyword.value,names):
            return True
    return False


def is_getattr_call(node):
    if not isinstance(node,ast.Call):
        return False
    name=dotted_callee(node.func)
    return bool(name) and name.split(".")[-1]=="getattr"


INDIRECT_BUILTIN_NAMES={"exec","eval","compile","setattr","globals","locals"}


def builtin_call_name(node):
    if not isinstance(node,ast.Call):
        return None
    name=dotted_callee(node.func)
    if not name:
        return None
    parts=name.split(".")
    if len(parts)==1:
        return parts[0] if parts[0] in INDIRECT_BUILTIN_NAMES else None
    if len(parts)==2 and parts[0]=="builtins" and parts[1] in INDIRECT_BUILTIN_NAMES:
        return parts[1]
    return None


def is_scope_dict_call(node):
    return isinstance(node,ast.Call) and builtin_call_name(node) in ("globals","locals")


def target_subscript_assigns_bound(target,bound):
    for node in ast.walk(target):
        if (isinstance(node,ast.Subscript)
            and isinstance(node.slice,ast.Constant)
            and node.slice.value==bound
            and isinstance(node.ctx,(ast.Store,ast.Del))):
            return True
    return False


def code_binds_bound(parsed,bound):
    for node in ast.walk(parsed):
        if isinstance(node,ast.Name) and isinstance(node.ctx,(ast.Store,ast.Del)) and node.id==bound:
            return True
        if isinstance(node,(ast.Assign,ast.AnnAssign,ast.AugAssign,ast.NamedExpr,ast.Delete)):
            if isinstance(node,(ast.Assign,ast.Delete)):
                targets=node.targets
            else:
                targets=[node.target]
            if any(target_subscript_assigns_bound(target,bound) for target in targets):
                return True
        if isinstance(node,ast.Call):
            name=builtin_call_name(node)
            if name in ("exec","eval"):
                return True
            if name=="setattr":
                if len(node.args)>=2:
                    attr=node.args[1]
                    if isinstance(attr,ast.Constant):
                        if attr.value==bound:
                            return True
                    else:
                        return True
                elif any(keyword.arg is None for keyword in node.keywords):
                    return True
                continue
            func=node.func
            if isinstance(func,ast.Attribute) and is_scope_dict_call(func.value):
                if func.attr=="__setitem__":
                    key=node.args[0] if node.args else next((kw.value for kw in node.keywords if kw.arg is None),None)
                    if key is None:
                        return True
                    if isinstance(key,ast.Constant):
                        if key.value==bound:
                            return True
                    else:
                        return True
                elif func.attr=="update":
                    if any(kw.arg==bound for kw in node.keywords):
                        return True
                    for keyword in node.keywords:
                        if keyword.arg is not None:
                            continue
                        if isinstance(keyword.value,ast.Dict):
                            for key in keyword.value.keys:
                                if key is None:
                                    return True
                                if isinstance(key,ast.Constant):
                                    if key.value==bound:
                                        return True
                                else:
                                    return True
                        else:
                            return True
                    for argument in node.args:
                        if isinstance(argument,ast.Dict):
                            for key in argument.keys:
                                if key is None:
                                    return True
                                if isinstance(key,ast.Constant):
                                    if key.value==bound:
                                        return True
                                else:
                                    return True
                        else:
                            return True
    return False


def exec_text_rebinds_name(text,bound,module):
    try:
        parsed=ast.parse(text)
    except (SyntaxError,RecursionError,MemoryError,ValueError):
        try:
            parsed=ast.parse(text,mode="eval")
        except (SyntaxError,RecursionError,MemoryError,ValueError):
            return True
    if file_rebinds_name(parsed,bound,module):
        return True
    return code_binds_bound(parsed,bound)


def exec_eval_rebinds_name(node,bound,module):
    argument=None
    if node.args:
        first=node.args[0]
        if isinstance(first,ast.Starred):
            return True
        argument=first
    else:
        for keyword in node.keywords:
            if keyword.arg in ("source","expression","expr","code"):
                argument=keyword.value
                break
    if argument is None:
        return False
    if isinstance(argument,ast.Constant):
        value=argument.value
        if isinstance(value,bytes):
            try:
                value=value.decode("utf-8")
            except UnicodeDecodeError:
                return True
        if isinstance(value,str):
            return exec_text_rebinds_name(value,bound,module)
        return False
    return True


def collect_target_names(target,names):
    if isinstance(target,ast.Name):
        names.add(target.id)
    elif isinstance(target,(ast.Tuple,ast.List)):
        for element in target.elts:
            collect_target_names(element,names)
    elif isinstance(target,ast.Starred):
        collect_target_names(target.value,names)


def file_defined_object_names(tree):
    names=set()
    for node in ast.walk(tree):
        if isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
            names.add(node.name)
        elif isinstance(node,ast.Assign):
            for target in node.targets:
                collect_target_names(target,names)
        elif isinstance(node,(ast.AnnAssign,ast.AugAssign,ast.NamedExpr)):
            collect_target_names(node.target,names)
        elif isinstance(node,(ast.For,ast.AsyncFor)):
            collect_target_names(node.target,names)
        elif isinstance(node,(ast.With,ast.AsyncWith)):
            for item in node.items:
                if item.optional_vars is not None:
                    collect_target_names(item.optional_vars,names)
        elif isinstance(node,ast.ExceptHandler) and node.name:
            names.add(node.name)
        elif isinstance(node,ast.comprehension):
            collect_target_names(node.target,names)
    for node in ast.walk(tree):
        if isinstance(node,ast.ClassDef):
            for child in ast.walk(node):
                if isinstance(child,(ast.FunctionDef,ast.AsyncFunctionDef)):
                    positional=child.args.posonlyargs+child.args.args
                    if positional:
                        names.add(positional[0].arg)
    imported=set()
    for node in ast.walk(tree):
        if isinstance(node,ast.Import):
            for alias in node.names:
                imported.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node,ast.ImportFrom):
            for alias in node.names:
                if alias.name!="*":
                    imported.add(alias.asname or alias.name)
    return names-imported


def root_object_name(node):
    while node is not None:
        if isinstance(node,ast.Name):
            return node.id
        if isinstance(node,ast.Attribute):
            node=node.value
        elif isinstance(node,ast.Subscript):
            node=node.value
        elif isinstance(node,ast.Call):
            node=node.func
        elif isinstance(node,ast.Starred):
            node=node.value
        elif isinstance(node,ast.NamedExpr):
            node=node.value
        else:
            return None
    return None


def attribute_base_defined(base,names):
    if isinstance(base,(ast.Dict,ast.List,ast.Set,ast.Tuple,ast.JoinedStr,
                        ast.ListComp,ast.SetComp,ast.DictComp,ast.GeneratorExp,ast.Lambda)):
        return True
    if isinstance(base,ast.Call) and dotted_callee(base.func)=="super":
        return True
    root=root_object_name(base)
    return root is not None and root in names


def import_module_names(tree):
    roots={"importlib"}
    functions={"import_module"}
    for node in ast.walk(tree):
        if isinstance(node,ast.Import):
            for alias in node.names:
                if alias.name=="importlib":
                    roots.add(alias.asname or "importlib")
        elif isinstance(node,ast.ImportFrom) and node.module=="importlib":
            for alias in node.names:
                if alias.name=="import_module":
                    functions.add(alias.asname or "import_module")
    return roots,functions


def is_import_module_call(node,roots,functions):
    if not isinstance(node,ast.Call):
        return False
    func=node.func
    if isinstance(func,ast.Name):
        return func.id in functions
    if isinstance(func,ast.Attribute) and func.attr=="import_module":
        base=dotted_callee(func.value)
        return base in roots or (base or "").split(".")[-1]=="importlib"
    return False


def indirect_call_possible(tree):
    names=callable_names_in_file(tree)
    roots,functions=import_module_names(tree)
    object_names=file_defined_object_names(tree)
    module_vars=set()
    indirect_vars=set()
    for node in ast.walk(tree):
        if isinstance(node,ast.Assign):
            targets=node.targets
            value=node.value
        elif isinstance(node,ast.AnnAssign):
            targets=[node.target]
            value=node.value
        elif isinstance(node,ast.NamedExpr):
            targets=[node.target]
            value=node.value
        else:
            continue
        if value is None:
            continue
        for target in targets:
            if not isinstance(target,ast.Name):
                continue
            if is_import_module_call(value,roots,functions):
                module_vars.add(target.id)
            elif (isinstance(value,ast.Subscript) or is_getattr_call(value)
                  or (isinstance(value,ast.Attribute) and isinstance(value.value,ast.Name)
                      and value.value.id in module_vars)):
                indirect_vars.add(target.id)
    for node in ast.walk(tree):
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and node.decorator_list:
            return True
        if isinstance(node,ast.Call):
            if builtin_call_name(node) is not None:
                return True
            func=node.func
            if isinstance(func,ast.Subscript):
                return True
            if is_getattr_call(func):
                return True
            if isinstance(func,ast.Name) and func.id in indirect_vars:
                return True
            if isinstance(func,ast.Attribute):
                base=func.value
                if is_import_module_call(base,roots,functions):
                    return True
                if isinstance(base,ast.Name) and base.id in module_vars:
                    return True
                if attribute_base_defined(base,object_names):
                    return True
            if call_passes_function(node,names):
                return True
        elif isinstance(node,(ast.Dict,ast.List,ast.Set,ast.Tuple,ast.ListComp,ast.SetComp,ast.DictComp,ast.GeneratorExp)):
            if container_stores_function(node,names):
                return True
        elif isinstance(node,(ast.Assign,ast.AnnAssign)):
            targets=node.targets if isinstance(node,ast.Assign) else [node.target]
            value=node.value
            if value is not None and (looks_like_function(value,names) or container_stores_function(value,names)):
                for target in targets:
                    if isinstance(target,(ast.Attribute,ast.Subscript)):
                        return True
    return False


def file_rebinds_name(tree,bound,module):
    for node in ast.walk(tree):
        if isinstance(node,ast.Module):
            if scope_rebinds_name(node,bound,module):
                return True
        elif isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
            if scope_has_global_name(node,bound) and scope_rebinds_name(node,bound,module):
                return True
        elif isinstance(node,ast.Call) and builtin_call_name(node) in ("exec","eval"):
            if exec_eval_rebinds_name(node,bound,module):
                return True
    return False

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
        indirect=indirect_call_possible(tree)
        for node in matches:
            bound=node.func.value.id
            shadow_reason="module name shadowed" if bound==module else "module alias shadowed"
            if (name_shadowed(tree,bound,module,node,parents)
                or type_parameter_shadowed(node,bound,parents)
                or local_target_import_shadowed(node,bound,module,parents)
                or wildcard_shadowed(tree,bound,module,node,parents)):
                return dict(status="unsupported_source",reason=shadow_reason,source_executed=False)
            if global_rebind_shadowed(tree,node,bound,module,parents):
                reason="module name rebound" if bound==module else "module alias rebound"
                return dict(status="unsupported_source",reason=reason,source_executed=False)
            if indirect and file_rebinds_name(tree,bound,module):
                reason=("module name may be rebound through an indirect call" if bound==module
                        else "module alias may be rebound through an indirect call")
                return dict(status="unsupported_source",reason=reason,source_executed=False)
            if (not local_target_import_restores(node,bound,module,parents)
                and module_binding_shadowed(tree,node,bound,module,parents)):
                reason="module name may be unbound" if bound==module else "module alias may be unbound"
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
