"""Bounded project-level Python fault triage and review-only repair proposals.
Reads explicitly selected files. Never imports project modules or executes code.
"""
import argparse
import ast
import builtins
import difflib
import hashlib
import json
from pathlib import Path
import re
import symtable
from collections import defaultdict, deque
import project_structure as inventory
from code_gate69 import verify

SCOPE = 'Static hints and finite behavioral checks, not runtime coverage or general correctness. No source edits or execution.'
MAX_CASES = 32

def digest(data):
    return hashlib.sha256(data).hexdigest()

def is_test_file(path):
    p=Path(path)
    name=p.name.lower()
    return name.startswith('test_') or name.endswith('_test.py') or name=='conftest.py' or any(part.lower() in ('test','tests') for part in p.parts[:-1])

def parse(data, name):
    tree = ast.parse(data, filename=name)
    if sum(1 for _ in ast.walk(tree)) > inventory.MAX_NODES:
        raise ValueError('AST node budget')
    compile(tree,name,'exec',dont_inherit=True)
    # Decode using Python's source encoding rules; patches are UTF-8 only.
    return tree

def parameters(fn):
    a=fn.args
    if a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or a.defaults or a.kw_defaults:
        return None
    return [x.arg for x in a.args]

def close_parameter(name, params):
    # Unique one-edit candidate only: substitution, insertion, deletion or adjacent swap.
    def near(a,b):
        if a==b or abs(len(a)-len(b))>1: return False
        if len(a)==len(b):
            ix=[i for i,(x,y) in enumerate(zip(a,b)) if x!=y]
            return len(ix)==1 or (len(ix)==2 and ix[1]==ix[0]+1 and a[ix[0]]==b[ix[1]] and a[ix[1]]==b[ix[0]])
        if len(a)>len(b): a,b=b,a
        return any(b[:i]+b[i+1:]==a for i in range(len(b)))
    matches=[p for p in params if len(p)>=3 and near(name,p)]
    return matches[0] if len(matches)==1 else None

def name_edit(data,node,replacement):
    # AST columns are byte offsets in UTF-8; never patch other bytes.
    lines=data.splitlines(keepends=True)
    start=sum(map(len,lines[:node.lineno-1]))+node.col_offset
    end=sum(map(len,lines[:node.end_lineno-1]))+node.end_col_offset
    if data[start:end]!=node.id.encode('utf-8'):
        raise ValueError('source offset mismatch')
    return {'start':start,'end':end,'old':node.id,'new':replacement}

def patch_name(data,node,replacement):
    edit=name_edit(data,node,replacement)
    return data[:edit['start']]+replacement.encode('utf-8')+data[edit['end']:]

def safe_value(v):
    if type(v) in (bool,int): return abs(v)<=100
    if type(v) is str: return len(v)<=128
    if type(v) is list: return len(v)<=32 and all(type(x) is int and abs(x)<=100 for x in v)
    return False

def validate_spec(spec):
    if type(spec) is not dict or set(spec)!={'search','validation'}:
        raise ValueError('expected search and validation suites')
    result={}
    for group in ('search','validation'):
        rows=spec[group]
        if type(rows) is not list or not 2<=len(rows)<=MAX_CASES:
            raise ValueError('expected 2–32 cases per suite')
        result[group]=[]
        seen=set()
        for row in rows:
            if type(row) is not dict or set(row)!={'args','expected'} or type(row['args']) is not list or not 1<=len(row['args'])<=4 or not all(safe_value(x) for x in row['args']) or not safe_value(row['expected']):
                raise ValueError('invalid case')
            key=json.dumps(row['args'],sort_keys=True)
            if key in seen: raise ValueError('duplicate input')
            seen.add(key)
            result[group].append((tuple(row['args']),row['expected']))
    if {json.dumps(x) for x,_ in result['search']} & {json.dumps(x) for x,_ in result['validation']}:
        raise ValueError('search and validation must be disjoint')
    return result

def affected(edges, target):
    rev=defaultdict(set)
    for a,b in edges: rev[b].add(a)
    seen={target}; q=deque([target])
    while q:
        for v in sorted(rev[q.popleft()]-seen):
            seen.add(v); q.append(v)
    return sorted(seen-{target})

def report(paths, specs=None):
    if not 1<=len(paths)<=inventory.MAX_FILES:
        raise ValueError('select 1–40 Python files')
    names=[Path(p).name for p in paths]
    if len(names)!=len(set(names)): raise ValueError('duplicate basenames')
    specs={} if specs is None else specs
    if type(specs) is not dict or any(type(k) is not str for k in specs): raise ValueError('invalid specs')
    suites={k:validate_spec(v) for k,v in specs.items()}
    rows={}; trees={}; raw={}; edges=set(); findings=[]; proposals=[]
    for path,name in zip(paths,names):
        data=inventory.read_source(path); raw[name]=data
        rows[name]={'file':name,'sha256':digest(data)}
        try:
            trees[name]=parse(data,name)
            rows[name]['status']='parsed'
        except (SyntaxError,ValueError,RecursionError) as e:
            rows[name]['status']='unparsed'
            findings.append({'file':name,'line':getattr(e,'lineno',None),'kind':'parse_error','message':str(e)[:240]})
    modules={Path(n).stem:n for n in names}
    for name,tree in trees.items():
        for n in ast.walk(tree):
            targets=[]
            if type(n) is ast.Import: targets=[a.name for a in n.names]
            if type(n) is ast.ImportFrom and n.level==0: targets=[n.module]
            for module in targets:
                if module in modules and modules[module]!=name:
                    edges.add((name,modules[module]))
    for name,tree in trees.items():
        try:
            text=raw[name].decode('utf-8')
            table=symtable.symtable(text,name,'exec')
        except (UnicodeError,SyntaxError,ValueError,RecursionError):
            continue
        known=set(table.get_identifiers()) | set(dir(builtins)) | {'__name__','__file__','__package__','__builtins__'}
        counts=defaultdict(int)
        for fn in tree.body:
            if type(fn) is ast.FunctionDef: counts[fn.name]+=1
        for fn in tree.body:
            if type(fn) is not ast.FunctionDef or counts[fn.name]!=1 or fn.decorator_list: continue
            params=parameters(fn)
            if not params or len(fn.body)!=1 or type(fn.body[0]) is not ast.Return or fn.body[0].value is None: continue
            expr=fn.body[0].value
            if any(isinstance(n,(ast.Lambda,ast.ListComp,ast.SetComp,ast.DictComp,ast.GeneratorExp,ast.NamedExpr)) for n in ast.walk(expr)): continue
            suspects=[n for n in ast.walk(expr) if type(n) is ast.Name and type(n.ctx) is ast.Load and n.id not in known and n.id not in params]
            for node in suspects:
                candidate=close_parameter(node.id,params)
                finding={'file':name,'function':fn.name,'line':node.lineno,'kind':'unresolved_name_hint','name':node.id,'possible_parameter':candidate,'affected_files':affected(edges,name)}
                findings.append(finding)
                if is_test_file(name): continue
                if candidate is None or len(suspects)!=1: continue
                changed=patch_name(raw[name],node,candidate)
                parse(changed,name)
                key=name+':'+fn.name
                # Only extract the standalone function for finite interpretation.
                before=ast.unparse(fn)
                new_tree=parse(changed,name)
                after=ast.unparse(next(n for n in new_tree.body if type(n) is ast.FunctionDef and n.name==fn.name))
                state='unverified_hint'
                evidence=None
                if key in suites:
                    cases=suites[key]
                    if any(len(args)!=len(params) for group in cases.values() for args,_ in group):
                        raise ValueError('case arity mismatch')
                    fit=verify(after,fn.name,params,cases['search'])
                    held=verify(after,fn.name,params,cases['validation']) if fit else False
                    original_fit=verify(before,fn.name,params,cases['search'])
                    original_held=verify(before,fn.name,params,cases['validation'])
                    evidence={'baseline_search':original_fit,'baseline_validation':original_held,'candidate_search':fit,'candidate_validation':held,'search_cases':len(cases['search']),'validation_cases':len(cases['validation'])}
                    state='validated_proposal' if fit and held and not original_fit else 'validation_failed'
                proposals.append({'file':name,'function':fn.name,'status':state,'base_sha256':digest(raw[name]),'candidate_sha256':digest(changed),'edit':name_edit(raw[name],node,candidate),'diff':''.join(difflib.unified_diff(text.splitlines(True),changed.decode('utf-8').splitlines(True),fromfile='a/'+name,tofile='b/'+name)),'evidence':evidence,'affected_files':affected(edges,name)})
    return {'format':'seth-project-triage-v1','scope':SCOPE,'files':list(rows.values()),'import_hints':[{'source':a,'target':b} for a,b in sorted(edges)],'findings':findings,'proposals':proposals,'live_edits':0,'project_code_executed':False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('files',nargs='+',type=Path)
    p.add_argument('--spec',type=Path)
    a=p.parse_args()
    specs=None
    if a.spec:
        with a.spec.open('rb') as f: data=f.read(65537)
        if len(data)>65536: p.error('spec too large')
        specs=json.loads(data)
    print(json.dumps(report(a.files,specs),indent=2))
if __name__=='__main__': main()
