"""Restricted AST interpreter for small pure return expressions.
Never executes generated Python. Unknown syntax is unverified, not a success.
"""
import ast
import operator

BIN = {ast.Add:operator.add, ast.Sub:operator.sub, ast.Mult:operator.mul,
       ast.Mod:operator.mod}
CMP = {ast.Eq:operator.eq, ast.NotEq:operator.ne, ast.Gt:operator.gt,
       ast.Lt:operator.lt, ast.GtE:operator.ge, ast.LtE:operator.le}
FUN = {'sum':sum,'sorted':sorted,'bool':bool,'len':len,'abs':abs}
def evaluate(node, env, fuel):
    fuel[0] -= 1
    if fuel[0] < 0: raise ValueError('budget')
    ev=lambda n:evaluate(n,env,fuel)
    t=type(node)
    if t is ast.Name:
        if node.id not in env: raise ValueError('unknown name')
        return env[node.id]
    if t is ast.Constant and type(node.value) in (int,bool) and abs(node.value)<=100:
        return node.value
    if t is ast.BinOp and type(node.op) in BIN:
        a,b=ev(node.left),ev(node.right)
        if type(a) is not int or type(b) is not int: raise ValueError('non-integer')
        v=BIN[type(node.op)](a,b)
        if abs(v)>1000000: raise ValueError('integer bound')
        return v
    if t is ast.Compare and len(node.ops)==1 and type(node.ops[0]) in CMP:
        return CMP[type(node.ops[0])](ev(node.left),ev(node.comparators[0]))
    if t is ast.Call and not node.keywords and len(node.args)==1 and type(node.func) is ast.Name and node.func.id in FUN and node.func.id not in env:
        return FUN[node.func.id](ev(node.args[0]))
    if t is ast.Call and not node.args and not node.keywords and type(node.func) is ast.Attribute and node.func.attr=='strip':
        value=ev(node.func.value)
        if type(value) is str: return value.strip()
    if t is ast.ListComp and len(node.generators)==1:
        g=node.generators[0]
        if g.is_async or type(g.target) is not ast.Name or len(g.ifs)>2: raise ValueError('unsupported comprehension')
        values=ev(g.iter)
        if type(values) not in (list,tuple) or len(values)>32: raise ValueError('iteration bound')
        out=[]
        for item in values:
            scope=dict(env,**{g.target.id:item})
            if all(evaluate(x,scope,fuel) for x in g.ifs):
                out.append(evaluate(node.elt,scope,fuel))
        return out
    raise ValueError('unsupported syntax')

def verify(source, name, args, cases):
    if not isinstance(source,str) or len(source)>2048: return False
    try:
        tree=ast.parse(source)
        if sum(1 for _ in ast.walk(tree))>128 or len(tree.body)!=1: return False
        f=tree.body[0]
        if type(f) is not ast.FunctionDef or f.name!=name or f.decorator_list or f.returns or f.type_comment or getattr(f,'type_params',[]): return False
        a=f.args
        if a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or a.defaults or a.kw_defaults or any(x.annotation for x in a.args): return False
        if [x.arg for x in a.args]!=list(args) or len(f.body)!=1 or type(f.body[0]) is not ast.Return: return False
        for values,expected in cases:
            value=evaluate(f.body[0].value,dict(zip(args,values)),[512])
            if type(value) is not type(expected) or value!=expected: return False
        return bool(cases)
    except (SyntaxError,ValueError,TypeError,KeyError,ZeroDivisionError,OverflowError,RecursionError):
        return False

LISTS=[[],[0],[1,-2,3],[2,2,-1,0],[-5,-4,7,8],[9,-3,1,2,-8]]
SPECS=[
 ('add',('x','y'),[((a,b),a+b) for a,b in [(0,0),(1,4),(-2,3),(8,-9),(-4,-7)]]),
 ('total',('records',),[((v,),sum(v)) for v in LISTS]),
 ('ordered',('array',),[((v,),sorted(v)) for v in LISTS]),
 ('nonempty',('array',),[((v,),bool(v)) for v in LISTS]),
 ('size',('elements',),[((v,),len(v)) for v in LISTS]),
 ('absolute',('lengths',),[((v,),[abs(x) for x in v]) for v in LISTS]),
 ('odd',('sequence',),[((v,),[x for x in v if x%2!=0]) for v in LISTS]),
 ('clean_strip',('address',),[((v,),v.strip()) for v in ('',' a ','  ab c\t','\n','no space')]),
]
