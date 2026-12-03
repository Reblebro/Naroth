"""Read-only educational provenance for short, straight-line Python examples.
Reports syntactic value flow, not runtime semantics. Never executes or changes code.
"""
import ast
import hashlib
import json
from pathlib import Path

OPS={ast.Add:'add',ast.Sub:'subtract',ast.Mult:'multiply',ast.FloorDiv:'floor divide'}

def trace(source):
    if not isinstance(source,str) or len(source.encode())>4096: raise ValueError('Expected source under 4096 bytes')
    try:
        tree=ast.parse(source,type_comments=True);compile(tree,'<reading>','exec')
    except (SyntaxError,ValueError,RecursionError) as e:raise ValueError('Invalid Python syntax') from e
    if len(list(ast.walk(tree)))>256 or len(tree.body)!=1 or not isinstance(tree.body[0],ast.FunctionDef):raise ValueError('Expected one short function')
    f=tree.body[0]; a=f.args
    if f.decorator_list or f.returns or f.type_comment or a.posonlyargs or a.vararg or a.kwonlyargs or a.kwarg or a.defaults or any(p.annotation for p in a.args):raise ValueError('Unsupported signature')
    if not f.body or not isinstance(f.body[-1],ast.Return) or len(f.body)>32:raise ValueError('Expected straight-line assignments and final return')
    env={p.arg:dict(kind='input',name=p.arg,line=f.lineno) for p in a.args}; steps=[]
    def expression(node):
        if isinstance(node,ast.Name):
            if node.id not in env:raise ValueError('Unknown value '+node.id)
            return env[node.id]
        if isinstance(node,ast.Constant) and type(node.value) in (int,bool,str):return dict(kind='literal',value=node.value,line=node.lineno)
        if isinstance(node,ast.BinOp) and type(node.op) in OPS:return dict(kind='operation',name=OPS[type(node.op)],line=node.lineno,inputs=[expression(node.left),expression(node.right)])
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id not in env and not node.keywords and len(node.args)<=4:return dict(kind='helper',name=node.func.id,line=node.lineno,inputs=[expression(v) for v in node.args],semantics='unknown')
        raise ValueError('Unsupported expression')
    for s in f.body[:-1]:
        if not isinstance(s,ast.Assign) or len(s.targets)!=1 or not isinstance(s.targets[0],ast.Name) or s.type_comment:raise ValueError('Unsupported statement')
        name=s.targets[0].id; env[name]=expression(s.value); steps.append(dict(name=name,line=s.lineno,source=ast.unparse(s.value)))
    result=expression(f.body[-1].value)
    # Do not serialize an exponentially expanded dependency tree for repeated aliases.
    queue=[result]; seen=set(); dependencies=[]
    while queue:
        n=queue.pop(); key=id(n)
        if key in seen:continue
        seen.add(key); dependencies.append({k:v for k,v in n.items() if k!='inputs'});queue.extend(reversed(n.get('inputs',[])))
    root={k:v for k,v in result.items() if k!='inputs'}
    return dict(scope=__doc__,sha256=hashlib.sha256(source.encode()).hexdigest(),function=f.name,assignments=steps,returned=root,dependencies=dependencies,executed=False)

def answer(prompt):
    import re
    lines=prompt.splitlines(); q=lines[-3]; choices=dict((l,v.strip()) for l,v in re.findall(r'([ABCD]):(.*?)(?= [ABCD]:|$)',lines[-2]))
    if set(choices)!=set('ABCD') or lines[-1]!='Answer:':raise ValueError('Expected four-choice reading format')
    root=trace('\n'.join(lines[:-3]))['returned']; kinds={'Returned operation?':'operation','Which input is returned?':'input','Which helper produces return?':'helper'}
    if kinds.get(q)!=root['kind']:raise ValueError('Question does not match supported return origin')
    hits=[k for k,v in choices.items() if v==root['name']]
    if len(hits)!=1:raise ValueError('Expected one matching answer')
    return hits[0]

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);a=p.parse_args()
    with a.source.open('rb') as f: raw=f.read(4097)
    print(json.dumps(trace(raw.decode('utf-8')),indent=2))
