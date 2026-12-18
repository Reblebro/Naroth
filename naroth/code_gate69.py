"""Bounded AST interpreter for pure Python return expressions. Never executes generated code."""
import ast
import operator

MAX_INT=1_000_000
MAX_SEQ=128
MAX_TEXT=1024
MAX_NODES=256
MAX_FUEL=2048
BIN={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Mod:operator.mod,ast.FloorDiv:operator.floordiv}
CMP={ast.Eq:operator.eq,ast.NotEq:operator.ne,ast.Gt:operator.gt,ast.Lt:operator.lt,ast.GtE:operator.ge,ast.LtE:operator.le}
FUN={'sum':sum,'sorted':sorted,'bool':bool,'len':len,'abs':abs,'min':min,'max':max,'all':all,'any':any}
UNARY={ast.UAdd:operator.pos,ast.USub:operator.neg,ast.Not:operator.not_}

def bounded(v,depth=0,budget=None):
    if budget is None: budget=[512]
    budget[0]-=1
    if budget[0]<0 or depth>4: raise ValueError('value complexity')
    if v is None: return None
    if type(v) in (bool,int) and abs(v)<=MAX_INT: return v
    if type(v) is str and len(v)<=MAX_TEXT: return v
    if type(v) in (list,tuple) and len(v)<=MAX_SEQ:
        for item in v: bounded(item,depth+1,budget)
        return v
    if type(v) is dict and len(v)<=MAX_SEQ:
        for key,value in v.items():
            bounded(key,depth+1,budget)
            bounded(value,depth+1,budget)
        return v
    raise ValueError('value outside supported bounds')

def exact(a,b):
    if type(a) is not type(b): return False
    if type(a) in (list,tuple):
        return len(a)==len(b) and all(exact(x,y) for x,y in zip(a,b))
    if type(a) is dict:
        if len(a)!=len(b): return False
        for key,value in a.items():
            if not any(exact(key,other) and exact(value,b[other]) for other in b): return False
        return True
    return a==b

def evaluate(node,env,fuel):
    fuel[0]-=1
    if fuel[0]<0: raise ValueError('budget')
    ev=lambda n:evaluate(n,env,fuel)
    t=type(node)
    if t is ast.Name:
        if node.id not in env: raise ValueError('unknown name')
        return env[node.id]
    if t is ast.Constant: return bounded(node.value)
    if t is ast.BinOp and type(node.op) in BIN:
        a,b=ev(node.left),ev(node.right)
        if type(node.op) is ast.Add and type(a) is str and type(b) is str:
            return bounded(a+b)
        if type(a) not in (int,bool) or type(b) not in (int,bool): raise ValueError('non-integer')
        return bounded(BIN[type(node.op)](a,b))
    if t is ast.UnaryOp and type(node.op) in UNARY:
        v=ev(node.operand)
        if type(node.op) is not ast.Not and type(v) not in (int,bool): raise ValueError('non-integer')
        return bounded(UNARY[type(node.op)](v))
    if t is ast.BoolOp and type(node.op) in (ast.And,ast.Or):
        for n in node.values:
            value=ev(n)
            if (type(node.op) is ast.And and not value) or (type(node.op) is ast.Or and value): return value
        return value
    if t is ast.IfExp:
        return ev(node.body if ev(node.test) else node.orelse)
    if t is ast.Compare:
        left=ev(node.left)
        for op,right in zip(node.ops,node.comparators):
            if type(op) not in CMP: raise ValueError('unsupported comparison')
            value=ev(right)
            if not CMP[type(op)](left,value): return False
            left=value
        return True
    if t in (ast.List,ast.Tuple):
        return bounded((list if t is ast.List else tuple)(ev(n) for n in node.elts))
    if t is ast.Dict:
        if len(node.keys)>MAX_SEQ: raise ValueError('literal bound')
        result={}
        for key,value in zip(node.keys,node.values):
            if key is None: raise ValueError('unsupported dict unpack')
            k=ev(key); v=ev(value)
            if type(k) not in (str,int,bool) and k is not None: raise ValueError('unsupported dict key')
            result[k]=v
        return bounded(result)
    if t is ast.Subscript:
        value=ev(node.value)
        if type(value) not in (list,tuple,str,dict): raise ValueError('unsupported indexing')
        if type(node.slice) is ast.Slice:
            if type(value) is dict: raise ValueError('unsupported dict slice')
            ix=[ev(x) if x is not None else None for x in (node.slice.lower,node.slice.upper,node.slice.step)]
            if any(x is not None and type(x) not in (int,bool) for x in ix): raise ValueError('invalid slice')
            return bounded(value[slice(*ix)])
        ix=ev(node.slice)
        if type(value) is dict:
            if type(ix) not in (str,int,bool) and ix is not None: raise ValueError('invalid dict key')
            if ix not in value: raise ValueError('missing dict key')
            return bounded(value[ix])
        if type(ix) not in (int,bool): raise ValueError('invalid index')
        return bounded(value[ix])
    if t is ast.Call and not node.keywords and len(node.args)==1 and type(node.func) is ast.Name and node.func.id in FUN and node.func.id not in env:
        return bounded(FUN[node.func.id](ev(node.args[0])))
    if t is ast.Call and not node.args and not node.keywords and type(node.func) is ast.Attribute and node.func.attr in ('strip','lower','upper'):
        value=ev(node.func.value)
        if type(value) is str: return getattr(value,node.func.attr)()
    if t is ast.Call and len(node.args)==1 and not node.keywords and type(node.func) is ast.Attribute and node.func.attr in ('startswith','endswith'):
        value=ev(node.func.value); part=ev(node.args[0])
        if type(value) is str and type(part) is str: return bool(getattr(value,node.func.attr)(part))
    if t is ast.ListComp and len(node.generators)==1:
        g=node.generators[0]
        if g.is_async or type(g.target) is not ast.Name or len(g.ifs)>2: raise ValueError('unsupported comprehension')
        values=ev(g.iter)
        if type(values) not in (list,tuple) or len(values)>MAX_SEQ: raise ValueError('iteration bound')
        out=[]
        for item in values:
            scope=dict(env,**{g.target.id:item})
            if all(evaluate(x,scope,fuel) for x in g.ifs):
                out.append(evaluate(node.elt,scope,fuel))
        return bounded(out)
    raise ValueError('unsupported syntax')

def validate_expression(node,scope):
    """Check every syntactic branch, including paths not exercised by examples.
    This is an allowlist of the bounded interpreter's grammar, not a proof of
    total correctness. Short-circuit arithmetic remains lazy at evaluation.
    """
    t=type(node)
    check=lambda n:validate_expression(n,scope)
    if t is ast.Name:
        if node.id not in scope or type(node.ctx) is not ast.Load:raise ValueError('unknown name')
        return
    if t is ast.Constant:bounded(node.value);return
    if t is ast.BinOp and type(node.op) in BIN:
        check(node.left);check(node.right);return
    if t is ast.UnaryOp and type(node.op) in UNARY:
        check(node.operand);return
    if t is ast.BoolOp and type(node.op) in (ast.And,ast.Or):
        for n in node.values:check(n)
        return
    if t is ast.IfExp:
        for n in (node.test,node.body,node.orelse):check(n)
        return
    if t is ast.Compare and all(type(op) in CMP for op in node.ops):
        check(node.left)
        for n in node.comparators:check(n)
        return
    if t in (ast.List,ast.Tuple):
        if len(node.elts)>MAX_SEQ:raise ValueError('literal bound')
        for n in node.elts:check(n)
        return
    if t is ast.Dict:
        if len(node.keys)>MAX_SEQ:raise ValueError('literal bound')
        for key,value in zip(node.keys,node.values):
            if key is None:raise ValueError('unsupported dict unpack')
            check(key);check(value)
        return
    if t is ast.Subscript:
        check(node.value)
        if type(node.slice) is ast.Slice:
            for n in (node.slice.lower,node.slice.upper,node.slice.step):
                if n is not None:check(n)
        else:check(node.slice)
        return
    if t is ast.Call and not node.keywords:
        if type(node.func) is ast.Name and node.func.id in FUN and node.func.id not in scope and len(node.args)==1:
            check(node.args[0]);return
        if type(node.func) is ast.Attribute and node.func.attr in ('strip','lower','upper') and not node.args:
            check(node.func.value);return
        if type(node.func) is ast.Attribute and node.func.attr in ('startswith','endswith') and len(node.args)==1:
            check(node.func.value);check(node.args[0]);return
    if t is ast.ListComp and len(node.generators)==1:
        g=node.generators[0]
        if g.is_async or type(g.target) is not ast.Name or len(g.ifs)>2:raise ValueError('unsupported comprehension')
        check(g.iter)
        child=scope|{g.target.id}
        for n in g.ifs:validate_expression(n,child)
        validate_expression(node.elt,child);return
    raise ValueError('unsupported expression structure')

def verify(source,name,args,cases,constants=None):
    if not isinstance(source,str) or len(source)>4096: return False
    try:
        if type(cases) not in (list,tuple) or not 1<=len(cases)<=128: return False
        globals_=dict(constants or {})
        for value in globals_.values(): bounded(value)
        tree=ast.parse(source)
        if sum(1 for _ in ast.walk(tree))>MAX_NODES or len(tree.body)!=1: return False
        compile(tree,'<proposal>','exec',dont_inherit=True)
        f=tree.body[0]
        if type(f) is not ast.FunctionDef or f.name!=name or f.decorator_list or f.returns or f.type_comment or getattr(f,'type_params',[]): return False
        a=f.args
        if a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or a.defaults or a.kw_defaults or any(x.annotation for x in a.args): return False
        if [x.arg for x in a.args]!=list(args) or len(f.body)!=1 or type(f.body[0]) is not ast.Return: return False
        validate_expression(f.body[0].value,set(args)|set(globals_))
        for values,expected in cases:
            if type(values) not in (list,tuple) or len(values)!=len(args): return False
            for v in values: bounded(v)
            bounded(expected)
            env=dict(globals_); env.update(zip(args,values))
            value=evaluate(f.body[0].value,env,[MAX_FUEL])
            if not exact(value,expected): return False
        return True
    except (SyntaxError,ValueError,TypeError,KeyError,ArithmeticError,IndexError,RecursionError): return False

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
