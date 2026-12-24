"""Bounded AST interpreter for pure Python return expressions. Never executes generated code."""
import ast
import operator

MAX_INT=1_000_000
MAX_SEQ=128
MAX_TEXT=1024
MAX_NODES=256
MAX_FUEL=2048
MAX_LITERALS=12
BIN={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Mod:operator.mod,ast.FloorDiv:operator.floordiv}
CMP={ast.Eq:operator.eq,ast.NotEq:operator.ne,ast.Gt:operator.gt,ast.Lt:operator.lt,ast.GtE:operator.ge,ast.LtE:operator.le}
FUN={'sum':sum,'sorted':sorted,'bool':bool,'len':len,'abs':abs,'min':min,'max':max,'all':all,'any':any}
UNARY={ast.UAdd:operator.pos,ast.USub:operator.neg,ast.Not:operator.not_}

def bounded(v,depth=0,budget=None):
    if budget is None: budget=[512]
    budget[0]-=1
    if budget[0]<0 or depth>4: raise ValueError('value complexity')
    if type(v) in (bool,int) and abs(v)<=MAX_INT: return v
    if type(v) is str and len(v)<=MAX_TEXT: return v
    if type(v) in (list,tuple) and len(v)<=MAX_SEQ:
        for item in v: bounded(item,depth+1,budget)
        return v
    raise ValueError('value outside supported bounds')

def exact(a,b):
    return type(a) is type(b) and (all(exact(x,y) for x,y in zip(a,b)) and len(a)==len(b) if type(a) in (list,tuple) else a==b)

def table_literals(node,in_table=False):
    # Bound lookup tables and branch chains, not repeated arithmetic constants.
    if type(node) is ast.IfExp:
        return sum(table_literals(x,True) for x in (node.test,node.body,node.orelse))
    if type(node) is ast.Compare:
        return sum(table_literals(x,True) for x in (node.left,*node.comparators))
    if type(node) in (ast.List,ast.Tuple):
        return sum(table_literals(x,True) for x in node.elts)
    if type(node) is ast.Constant and type(node.value) in (bool,int,str):
        return int(in_table)
    return sum(table_literals(x,in_table) for x in ast.iter_child_nodes(node))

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
    if t is ast.Subscript:
        value=ev(node.value)
        if type(value) not in (list,tuple,str): raise ValueError('unsupported indexing')
        if type(node.slice) is ast.Slice:
            ix=[ev(x) if x is not None else None for x in (node.slice.lower,node.slice.upper,node.slice.step)]
            if any(x is not None and type(x) not in (int,bool) for x in ix): raise ValueError('invalid slice')
            return bounded(value[slice(*ix)])
        ix=ev(node.slice)
        if type(ix) not in (int,bool): raise ValueError('invalid index')
        return bounded(value[ix])
    if t is ast.Call and not node.keywords and len(node.args)==1 and type(node.func) is ast.Name and node.func.id in FUN and node.func.id not in env:
        return bounded(FUN[node.func.id](ev(node.args[0])))
    if t is ast.Call and not node.args and not node.keywords and type(node.func) is ast.Attribute and node.func.attr=='strip':
        value=ev(node.func.value)
        if type(value) is str: return value.strip()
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
        if type(node.func) is ast.Attribute and node.func.attr=='strip' and not node.args:
            check(node.func.value);return
    if t is ast.ListComp and len(node.generators)==1:
        g=node.generators[0]
        if g.is_async or type(g.target) is not ast.Name or len(g.ifs)>2:raise ValueError('unsupported comprehension')
        check(g.iter)
        child=scope|{g.target.id}
        for n in g.ifs:validate_expression(n,child)
        validate_expression(node.elt,child);return
    raise ValueError('unsupported expression structure')

def verify(source,name,args,cases):
    if not isinstance(source,str) or len(source)>4096: return False
    try:
        if type(cases) not in (list,tuple) or not 1<=len(cases)<=128: return False
        tree=ast.parse(source)
        if sum(1 for _ in ast.walk(tree))>MAX_NODES or len(tree.body)!=1: return False
        compile(tree,'<proposal>','exec',dont_inherit=True)
        f=tree.body[0]
        if type(f) is not ast.FunctionDef or f.name!=name or f.decorator_list or f.returns or f.type_comment or getattr(f,'type_params',[]): return False
        a=f.args
        if a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or a.defaults or a.kw_defaults or any(x.annotation for x in a.args): return False
        if [x.arg for x in a.args]!=list(args) or len(f.body)!=1 or type(f.body[0]) is not ast.Return: return False
        validate_expression(f.body[0].value,set(args))
        if table_literals(tree)>MAX_LITERALS:
            return False
        for values,expected in cases:
            if type(values) not in (list,tuple) or len(values)!=len(args): return False
            for v in values: bounded(v)
            bounded(expected)
            value=evaluate(f.body[0].value,dict(zip(args,values)),[MAX_FUEL])
            if not exact(value,expected): return False
        for values,expected in hidden_cases(name,args,cases) or ():
            for v in values: bounded(v)
            bounded(expected)
            value=evaluate(f.body[0].value,dict(zip(args,values)),[MAX_FUEL])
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

# Extra owner-controlled cases for the known specs. They are used only when the
# caller supplies the exact public spec cases above. This stops a lookup table of
# the published examples from passing as a general implementation.
HIDDEN_CASES={
 ('add',('x','y')):[((3,5),8),((-1,-1),-2),((100,-40),60),((7,0),7)],
 ('total',('records',)):[(([5],),5),(([1,2,3,4],),10),(([-2,0,2],),0),(([10,-10],),0)],
 ('ordered',('array',)):[(([3,1,2],),[1,2,3]),(([-1,-5,0,2],),[-5,-1,0,2]),(([4],),[4]),(([2,1,2],),[1,2,2])],
 ('nonempty',('array',)):[(([1],),True),(([0],),True),(([],),False),(([1,2],),True)],
 ('size',('elements',)):[(([1,2],),2),(([9,8,7,6,5],),5),(([],),0),(([[1,2],[3]],),2)],
 ('absolute',('lengths',)):[(([-1,2,-3],),[1,2,3]),(([0],),[0]),(([-100,100],),[100,100]),(([],),[])],
 ('odd',('sequence',)):[(([1,2,3],),[1,3]),(([-3,-2,-1,0],),[-3,-1]),(([],),[]),(([7],),[7])],
 ('clean_strip',('address',)):[(('\t x \n',),'x'),(('abc',),'abc'),(('  two  words  ',),'two  words'),((' \n\t',),'')],
}

def hidden_cases(name,args,cases):
    key=(name,tuple(args))
    known=next((c for n,a,c in SPECS if n==name and tuple(a)==tuple(args)),None)
    if known is None or type(cases) not in (list,tuple) or len(cases)!=len(known): return None
    for given,ref in zip(cases,known):
        if type(given) not in (list,tuple) or len(given)!=2: return None
        values,expected=given; ref_values,ref_expected=ref
        if type(values) not in (list,tuple) or tuple(values)!=tuple(ref_values): return None
        try:
            if not exact(expected,ref_expected): return None
        except RecursionError: return None
    return HIDDEN_CASES.get(key,())
