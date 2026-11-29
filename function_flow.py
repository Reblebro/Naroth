"""Static value provenance for small, detached teaching examples with conditional branches.
No code execution, file editing, or dynamic imports. Not a runtime correctness proof.
"""
import ast
import hashlib
import json
from pathlib import Path
from reading_trace import OPS

MAX_NODES=512
MAX_STEPS=512
MAX_DEPTH=12
COMPARISONS={ast.Eq:"equal",ast.NotEq:"not equal",ast.Lt:"less",ast.LtE:"less or equal",ast.Gt:"greater",ast.GtE:"greater or equal"}

def analyze(source, entry):
    if not isinstance(source,str) or len(source.encode())>8192: raise ValueError('Source exceeds 8192 bytes')
    try:
        tree=ast.parse(source,type_comments=True); compile(tree,'<flow>','exec')
    except (SyntaxError,ValueError,RecursionError) as e: raise ValueError('Invalid source') from e
    if len(list(ast.walk(tree)))>MAX_NODES or not 1<=len(tree.body)<=12: raise ValueError('Module size limit')
    functions={}
    for f in tree.body:
        if not isinstance(f,ast.FunctionDef) or f.name in functions: raise ValueError('Expected unique standalone functions')
        a=f.args
        if f.decorator_list or f.returns or f.type_comment or a.posonlyargs or a.vararg or a.kwonlyargs or a.kwarg or a.defaults or any(p.annotation for p in a.args): raise ValueError('Unsupported signature')
        if not f.body or not isinstance(f.body[-1],ast.Return) or len(f.body)>32: raise ValueError('Expected final return')
        functions[f.name]=f
    if entry not in functions: raise ValueError('Unknown entry function')
    # Check every function, including unused definitions, for unsupported syntax.
    def check(n, local):
        if isinstance(n,ast.Name) and n.id in local:return
        if isinstance(n,ast.Constant) and type(n.value) in (int,bool,str):return
        if isinstance(n,ast.BinOp) and type(n.op) in OPS:
            check(n.left,local);check(n.right,local);return
        if isinstance(n,ast.Compare) and len(n.ops)==1 and type(n.ops[0]) in COMPARISONS:
            check(n.left,local);check(n.comparators[0],local);return
        if isinstance(n,ast.IfExp):
            check(n.test,local);check(n.body,local);check(n.orelse,local);return
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in functions and n.func.id not in local and not n.keywords and len(n.args)==len(functions[n.func.id].args.args):
            for v in n.args:check(v,local)
            return
        raise ValueError('Unsupported expression or unresolved name')
    def assignments(body):
        result=set()
        for s in body:
            if isinstance(s,ast.Assign) and len(s.targets)==1 and isinstance(s.targets[0],ast.Name) and not s.type_comment:
                result.add(s.targets[0].id)
            elif isinstance(s,ast.If):
                result.update(assignments(s.body));result.update(assignments(s.orelse))
            else:raise ValueError('Unsupported statement')
        return result
    def check_body(body, local):
        local=set(local)
        for s in body:
            if isinstance(s,ast.Assign):
                check(s.value,local);local.add(s.targets[0].id)
            else:
                check(s.test,local)
                local=check_body(s.body,local)&check_body(s.orelse,local)
        return local
    for f in functions.values():
        local={p.arg for p in f.args.args}
        # Names assigned anywhere in a function shadow global helpers.
        if assignments(f.body[:-1]).intersection(functions):raise ValueError('Local shadows helper')
        check(f.body[-1].value,check_body(f.body[:-1],local))
    nodes=[];calls=[];steps=0
    def tick():
        nonlocal steps
        steps+=1
        if steps>MAX_STEPS:raise ValueError('Analysis step limit')
    def node(kind,owner,line,inputs=(),**meta):
        i=len(nodes);nodes.append(dict(id=i,kind=kind,owner=owner,line=line,inputs=list(inputs),**meta));return i
    def visit(name,args,stack,site=None):
        tick()
        if name in stack or len(stack)>=MAX_DEPTH:raise ValueError('Recursive or excessively deep call')
        f=functions[name];env=dict(zip((p.arg for p in f.args.args),args));stack=stack+(name,)
        def select(test,yes,no,line):
            if yes==no:return yes
            return node('choice',name,line,[test,yes,no],condition=test,alternatives=[yes,no])
        def expr(n,scope):
            tick()
            if isinstance(n,ast.Name):return scope[n.id]
            if isinstance(n,ast.Constant):return node('literal',name,n.lineno,value=n.value)
            if isinstance(n,ast.BinOp):return node('operation',name,n.lineno,[expr(n.left,scope),expr(n.right,scope)],name=OPS[type(n.op)])
            if isinstance(n,ast.Compare):return node('comparison',name,n.lineno,[expr(n.left,scope),expr(n.comparators[0],scope)],name=COMPARISONS[type(n.ops[0])])
            if isinstance(n,ast.IfExp):return select(expr(n.test,scope),expr(n.body,scope),expr(n.orelse,scope),n.lineno)
            actual=[expr(v,scope) for v in n.args]; target=n.func.id
            result=visit(target,actual,stack,n.lineno)
            calls.append(dict(caller=name,callee=target,line=n.lineno,arguments=actual,result=result))
            return result
        def block(body,scope):
            scope=dict(scope)
            for s in body:
                if isinstance(s,ast.Assign):scope[s.targets[0].id]=expr(s.value,scope)
                else:
                    tick()
                    condition=expr(s.test,scope)
                    yes=block(s.body,scope);no=block(s.orelse,scope)
                    scope={k:select(condition,yes[k],no[k],s.lineno) for k in sorted(yes.keys()&no.keys())}
            return scope
        return expr(f.body[-1].value,block(f.body[:-1],env))
    f=functions[entry]; inputs=[node('input',entry,f.lineno,name=p.arg) for p in f.args.args]
    result=visit(entry,inputs,()); seen=set();queue=[result]
    while queue:
        i=queue.pop()
        if i in seen:continue
        seen.add(i);queue.extend(nodes[i]['inputs'])
    # Separate provenance of possible returned values from predicates selecting them.
    # Both branches are inspected without executing or deciding the condition.
    roles=set();todo=[(result,'value')]
    while todo:
        i,role=todo.pop()
        if (i,role) in roles:continue
        roles.add((i,role));n=nodes[i]
        if n['kind']=='choice':
            todo.append((n['condition'],'control'))
            todo.extend((v,role) for v in n['alternatives'])
        else:todo.extend((v,role) for v in n['inputs'])
    return dict(scope='Static syntactic value provenance, not runtime semantics; both branches inspected; discarded computations can still raise exceptions',entry=entry,sha256=hashlib.sha256(source.encode()).hexdigest(),returned=nodes[result],return_inputs=[n['name'] for n in nodes if n['kind']=='input' and n['id'] in seen],value_inputs=[n['name'] for n in nodes if n['kind']=='input' and (n['id'],'value') in roles],control_inputs=[n['name'] for n in nodes if n['kind']=='input' and (n['id'],'control') in roles],return_nodes=sorted(seen),nodes=nodes,calls=calls,steps=steps,executed=False)

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('entry');a=p.parse_args()
    with a.source.open('rb') as f:raw=f.read(8193)
    print(json.dumps(analyze(raw.decode('utf-8'),a.entry),indent=2))
if __name__=='__main__':main()
