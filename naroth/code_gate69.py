"""Bounded AST interpreter for pure Python return expressions and small pure functions.
It never executes repository code or generated code.
"""
import ast
import operator
import unicodedata
from pathlib import PurePosixPath

MAX_INT=(1<<256)-1
MAX_SEQ=128
MAX_TEXT=1024
MAX_NODES=256
MAX_FUEL=2048
MAX_STATEMENTS=64
MAX_LOOP_ITERATIONS=64
MAX_CALL_DEPTH=4
BIN={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Mod:operator.mod,ast.FloorDiv:operator.floordiv}
CMP={ast.Eq:operator.eq,ast.NotEq:operator.ne,ast.Gt:operator.gt,ast.Lt:operator.lt,ast.GtE:operator.ge,ast.LtE:operator.le}
CMP_OPS=tuple(CMP)+(ast.In,ast.NotIn,ast.Is,ast.IsNot)
FUN={'sum':sum,'sorted':sorted,'bool':bool,'len':len,'abs':abs,'min':min,'max':max,'all':all,'any':any}
UNARY={ast.UAdd:operator.pos,ast.USub:operator.neg,ast.Not:operator.not_}
SAFE_GLOBALS={'int':int,'str':str,'bool':bool,'list':list,'tuple':tuple,'type':type,
              'PurePosixPath':PurePosixPath,'frozenset':frozenset}
_SAFE_TYPE_OBJECTS=frozenset((int,str,bool,list,tuple,dict,set,frozenset,PurePosixPath))
_SAFE_EXCEPTIONS={'ValueError','TypeError','KeyError','IndexError','RuntimeError','ZeroDivisionError'}
_UNICODE_CALLS={'combining':unicodedata.combining,'category':unicodedata.category,
                'east_asian_width':unicodedata.east_asian_width}

class GuardRaised(Exception):
    """A bounded raise statement was reached while checking a candidate."""
    def __init__(self,name=''):
        super().__init__(name)
        self.name=name

def bounded(v,depth=0,budget=None):
    if budget is None: budget=[512]
    budget[0]-=1
    if budget[0]<0 or depth>4: raise ValueError('value complexity')
    if v is None: return None
    if type(v) in (bool,int):
        if abs(v)>MAX_INT: raise ValueError('integer outside supported bounds')
        return v
    if type(v) is str and len(v)<=MAX_TEXT: return v
    if type(v) in (list,tuple) and len(v)<=MAX_SEQ:
        for item in v: bounded(item,depth+1,budget)
        return v
    if type(v) in (set,frozenset) and len(v)<=MAX_SEQ:
        for item in v: bounded(item,depth+1,budget)
        return v
    if type(v) is dict and len(v)<=MAX_SEQ:
        for key,value in v.items():
            bounded(key,depth+1,budget)
            bounded(value,depth+1,budget)
        return v
    if type(v) is type and v in _SAFE_TYPE_OBJECTS: return v
    if type(v) is PurePosixPath and len(str(v))<=MAX_TEXT: return v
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
    if type(a) in (set,frozenset):
        return a==b
    return a==b

def _safe_type_spec(value):
    if type(value) is type and value in _SAFE_TYPE_OBJECTS: return True
    if type(value) in (tuple,list) and len(value)<=8 and all(type(item) is type and item in _SAFE_TYPE_OBJECTS for item in value): return True
    return False

def _range_value(args):
    if not 1<=len(args)<=2: raise ValueError('range arity')
    if any(type(arg) not in (int,bool) for arg in args): raise ValueError('range requires integers')
    r=range(*args)
    if len(r)>MAX_SEQ: raise ValueError('range bound')
    return tuple(r)

def _construct_value(name,args):
    if name=='frozenset':
        if len(args)!=1 or type(args[0]) not in (list,tuple,set,frozenset): raise ValueError('frozenset argument')
        return bounded(frozenset(args[0]))
    if name in ('list','tuple'):
        if not args: return bounded((list if name=='list' else tuple)())
        if len(args)!=1 or type(args[0]) not in (list,tuple,str,set,frozenset): raise ValueError('sequence constructor argument')
        return bounded((list if name=='list' else tuple)(args[0]))
    if name=='str':
        if not args: return ''
        if len(args)!=1: raise ValueError('str arity')
        value=args[0]
        if type(value) not in (str,int,bool,type(None),PurePosixPath): raise ValueError('str argument')
        return bounded(str(value))
    if name=='int':
        if not args: return 0
        if len(args)!=1 or type(args[0]) not in (int,bool): raise ValueError('int argument')
        return bounded(int(args[0]))
    if name=='bool':
        if not args: return False
        if len(args)!=1: raise ValueError('bool arity')
        return bool(args[0])
    if name=='PurePosixPath':
        if len(args)!=1 or type(args[0]) is not str: raise ValueError('pure path argument')
        return bounded(PurePosixPath(args[0]))
    raise ValueError('unsupported constructor')

def evaluate(node,env,fuel,functions=None,depth=0,stack=(),globals_=None):
    fuel[0]-=1
    if fuel[0]<0: raise ValueError('budget')
    ev=lambda n:evaluate(n,env,fuel,functions,depth,stack,globals_)
    t=type(node)
    if t is ast.Name:
        if node.id in env: return env[node.id]
        if node.id in SAFE_GLOBALS: return SAFE_GLOBALS[node.id]
        raise ValueError('unknown name')
    if t is ast.Constant: return bounded(node.value)
    if t is ast.BinOp and (type(node.op) in BIN or type(node.op) in (ast.LShift,ast.RShift)):
        a,b=ev(node.left),ev(node.right)
        if type(a) is str and type(b) is str and type(node.op) is ast.Add:
            return bounded(a+b)
        if type(node.op) is ast.Add and type(a) in (list,tuple) and type(b) is type(a):
            return bounded(a+b)
        if type(node.op) is ast.Mult:
            seq,count=(a,b) if type(a) in (list,tuple,str) and type(b) in (int,bool) else ((b,a) if type(b) in (list,tuple,str) and type(a) in (int,bool) else (None,None))
            if seq is not None:
                if count<=0 or not seq: return bounded(seq[:0])
                cap=MAX_TEXT if type(seq) is str else MAX_SEQ
                if count>cap//len(seq): raise ValueError('sequence repetition bound')
                return bounded(seq*count)
        if type(a) not in (int,bool) or type(b) not in (int,bool): raise ValueError('non-integer')
        if type(node.op) in (ast.LShift,ast.RShift):
            if type(node.op) is ast.RShift and b<0: raise ValueError('negative shift')
            if b<0 or b>256: raise ValueError('shift bound')
            return bounded(a<<b if type(node.op) is ast.LShift else a>>b)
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
        for op,comparator in zip(node.ops,node.comparators):
            right=ev(comparator)
            if type(op) in CMP:
                ok=CMP[type(op)](left,right)
            elif type(op) is ast.In:
                if type(right) not in (list,tuple,str,dict,set,frozenset): raise ValueError('unsupported membership')
                ok=left in right
            elif type(op) is ast.NotIn:
                if type(right) not in (list,tuple,str,dict,set,frozenset): raise ValueError('unsupported membership')
                ok=left not in right
            elif type(op) is ast.Is: ok=left is right
            elif type(op) is ast.IsNot: ok=left is not right
            else: raise ValueError('unsupported comparison')
            if not ok: return False
            left=right
        return True
    if t in (ast.List,ast.Tuple,ast.Set):
        values=[ev(n) for n in node.elts]
        if t is ast.Tuple: return bounded(tuple(values))
        if t is ast.List: return bounded(list(values))
        return bounded(set(values))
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
    if t is ast.Attribute and isinstance(node.ctx,ast.Load) and node.attr=='parts':
        value=ev(node.value)
        if type(value) is PurePosixPath: return bounded(value.parts)
        raise ValueError('unsupported attribute')
    if t is ast.Call and not node.keywords:
        f=node.func; args=[ev(arg) for arg in node.args]
        if type(f) is ast.Name:
            name=f.id
            if functions and name in functions and name not in env:
                if depth>=MAX_CALL_DEPTH or name in stack: raise ValueError('call depth')
                helper=functions[name]
                if len(args)!=len(helper.args.args): raise ValueError('call arity')
                for value in args: bounded(value)
                return evaluate_function(helper,args,globals_ or {},fuel,functions,depth+1,stack+(name,))
            if name=='type' and len(args)==1:
                value=type(args[0])
                if value in _SAFE_TYPE_OBJECTS: return value
                raise ValueError('unsupported type result')
            if name=='isinstance' and len(args)==2:
                if not _safe_type_spec(args[1]): raise ValueError('isinstance type argument')
                return isinstance(args[0],args[1])
            if name in ('frozenset','list','tuple','str','int','bool','PurePosixPath'):
                return _construct_value(name,args)
            if name=='range': return bounded(_range_value(args))
            if name=='ord' and len(args)==1 and type(args[0]) is str and len(args[0])==1:
                return bounded(ord(args[0]))
            if name in FUN and len(args)==1 and name not in env:
                return bounded(FUN[name](args[0]))
            raise ValueError('unsupported call')
        if type(f) is ast.Attribute:
            attr=f.attr
            if (isinstance(f.value,ast.Name) and f.value.id=='unicodedata'
                    and attr in _UNICODE_CALLS and len(args)==1):
                value=args[0]
                if type(value) is not str or len(value)!=1: raise ValueError('unicode argument')
                return bounded(_UNICODE_CALLS[attr](value))
            if attr in ('strip','lower','upper') and not args:
                value=ev(f.value)
                if type(value) is str: return getattr(value,attr)()
            if attr in ('startswith','endswith') and len(args)==1:
                value=ev(f.value); part=args[0]
                if type(value) is str and (type(part) is str or (type(part) is tuple and all(type(x) is str for x in part))):
                    return bool(getattr(value,attr)(part))
            if attr=='bit_length' and not args:
                value=ev(f.value)
                if type(value) in (int,bool): return bounded(int(value).bit_length())
            if attr=='split' and len(args) in (0,1):
                value=ev(f.value)
                if type(value) is str:
                    result=value.split(*args) if args else value.split()
                    if len(result)>MAX_SEQ: raise ValueError('split bound')
                    return bounded(result)
            if attr=='is_absolute' and not args:
                value=ev(f.value)
                if type(value) is PurePosixPath: return value.is_absolute()
            raise ValueError('unsupported method')
        raise ValueError('unsupported call')
    if t in (ast.ListComp,ast.GeneratorExp) and len(node.generators)==1:
        g=node.generators[0]
        if g.is_async or type(g.target) is not ast.Name or len(g.ifs)>2: raise ValueError('unsupported comprehension')
        values=ev(g.iter)
        if type(values) is str:
            if len(values)>MAX_SEQ: raise ValueError('iteration bound')
        elif type(values) not in (list,tuple) or len(values)>MAX_SEQ:
            raise ValueError('iteration bound')
        out=[]
        for item in values:
            scope=dict(env,**{g.target.id:item})
            if all(evaluate(x,scope,fuel,functions,depth,stack,globals_) for x in g.ifs):
                out.append(evaluate(node.elt,scope,fuel,functions,depth,stack,globals_))
        return bounded(out)
    if t is ast.JoinedStr:
        if len(node.values)>MAX_SEQ: raise ValueError('text bound')
        parts=[]
        for item in node.values:
            if isinstance(item,ast.Constant) and type(item.value) is str:
                parts.append(item.value)
            elif isinstance(item,ast.FormattedValue) and item.conversion==-1 and item.format_spec is None:
                value=evaluate(item.value,env,fuel,functions,depth,stack,globals_)
                if type(value) not in (str,int,bool,type(None),PurePosixPath): raise ValueError('f-string value')
                parts.append(str(value))
            else:
                raise ValueError('unsupported f-string')
        return bounded(''.join(parts))
    raise ValueError('unsupported syntax')

def _validate_expression(node,scope,functions,state):
    state['nodes']=state.get('nodes',0)+1
    if state['nodes']>MAX_NODES*4: raise ValueError('node bound')
    t=type(node)
    check=lambda n:_validate_expression(n,scope,functions,state)
    if t is ast.Name:
        if node.id not in scope and node.id not in SAFE_GLOBALS: raise ValueError('unknown name')
        if not isinstance(node.ctx,ast.Load): raise ValueError('unsupported name context')
        return
    if t is ast.Constant: bounded(node.value);return
    if t is ast.BinOp and (type(node.op) in BIN or type(node.op) in (ast.LShift,ast.RShift)):
        check(node.left);check(node.right);return
    if t is ast.UnaryOp and type(node.op) in UNARY:
        check(node.operand);return
    if t is ast.BoolOp and type(node.op) in (ast.And,ast.Or):
        for n in node.values:check(n)
        return
    if t is ast.IfExp:
        for n in (node.test,node.body,node.orelse):check(n)
        return
    if t is ast.Compare and all(type(op) in CMP_OPS for op in node.ops):
        check(node.left)
        for n in node.comparators:check(n)
        return
    if t in (ast.List,ast.Tuple,ast.Set):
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
    if t is ast.Attribute and isinstance(node.ctx,ast.Load) and node.attr=='parts':
        check(node.value);return
    if t is ast.Call and not node.keywords:
        f=node.func
        if type(f) is ast.Name:
            name=f.id; args=node.args
            if name in FUN and len(args)==1:
                check(args[0]);return
            if name=='type' and len(args)==1:
                check(args[0]);return
            if name=='isinstance' and len(args)==2:
                check(args[0]);check(args[1]);return
            if name in ('frozenset','list','tuple','str','int','bool') and len(args) in (0,1):
                for n in args:check(n)
                return
            if name=='PurePosixPath' and len(args)==1:
                check(args[0]);return
            if name=='range' and len(args) in (1,2):
                for n in args:check(n)
                return
            if name=='ord' and len(args)==1:
                check(args[0]);return
            if functions and name in functions:
                helper=functions[name]
                if len(args)!=len(helper.args.args): raise ValueError('helper arity')
                for n in args:check(n)
                _validate_helper(name,functions,state['globals_scope'],state)
                return
        if type(f) is ast.Attribute:
            attr=f.attr; args=node.args
            if (isinstance(f.value,ast.Name) and f.value.id=='unicodedata'
                    and attr in _UNICODE_CALLS and len(args)==1):
                check(args[0]);return
            if attr in ('strip','lower','upper') and not args:
                check(f.value);return
            if attr in ('startswith','endswith') and len(args)==1:
                check(f.value);check(args[0]);return
            if attr=='bit_length' and not args:
                check(f.value);return
            if attr=='split' and len(args) in (0,1):
                check(f.value)
                for n in args:check(n)
                return
            if attr=='is_absolute' and not args:
                check(f.value);return
        raise ValueError('unsupported expression structure')
    if t in (ast.ListComp,ast.GeneratorExp) and len(node.generators)==1:
        g=node.generators[0]
        if g.is_async or type(g.target) is not ast.Name or len(g.ifs)>2:raise ValueError('unsupported comprehension')
        check(g.iter)
        child=scope|{g.target.id}
        for n in g.ifs:_validate_expression(n,child,functions,state)
        _validate_expression(node.elt,child,functions,state);return
    if t is ast.JoinedStr:
        if len(node.values)>MAX_SEQ: raise ValueError('text bound')
        for item in node.values:
            if isinstance(item,ast.Constant) and type(item.value) is str:
                bounded(item.value)
            elif isinstance(item,ast.FormattedValue) and item.conversion==-1 and item.format_spec is None:
                _validate_expression(item.value,scope,functions,state)
            else:
                raise ValueError('unsupported f-string')
        return
    raise ValueError('unsupported expression structure')

def validate_expression(node,scope,functions=None):
    state={'nodes':0,'validated':set(),'stack':(),'globals_scope':set(scope)}
    _validate_expression(node,set(scope),functions,state)

def _validate_helper(name,functions,globals_scope,state):
    if name in state['validated']: return
    if name in state['stack'] or len(state['stack'])>=MAX_CALL_DEPTH+1:
        raise ValueError('recursive or deep helper')
    if not functions or name not in functions: raise ValueError('unknown helper')
    helper=functions[name]
    if not isinstance(helper,ast.FunctionDef): raise ValueError('unsupported helper shape')
    state['stack']=state['stack']+(name,)
    params=[arg.arg for arg in helper.args.args]
    if not _validate_function(helper,name,params,globals_scope,functions,state):
        raise ValueError('unsupported helper')
    state['stack']=state['stack'][:-1]
    state['validated'].add(name)

def _docstring_body(body):
    if (body and isinstance(body[0],ast.Expr) and isinstance(body[0].value,ast.Constant)
            and type(body[0].value.value) is str and len(body[0].value.value)<=MAX_TEXT):
        return body[1:]
    return body

def _validate_function(node,name,params,globals_scope,functions,state):
    if not isinstance(node,ast.FunctionDef) or node.name!=name:
        return False
    if (node.decorator_list or node.type_comment or getattr(node,'type_params',[])):
        return False
    args=node.args
    if args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg:
        return False
    if [arg.arg for arg in args.args]!=list(params):
        return False
    if sum(1 for _ in ast.walk(node))>MAX_NODES:
        return False
    scope=set(globals_scope)|set(params)|set(SAFE_GLOBALS)
    state['globals_scope']=set(globals_scope)

    def block(stmts,current,assigned):
        nonlocal state
        for stmt in stmts:
            state['statements']=state.get('statements',0)+1
            if state['statements']>MAX_STATEMENTS: raise ValueError('statement bound')
            if isinstance(stmt,ast.Return):
                if stmt.value is not None:
                    _validate_expression(stmt.value,current,functions,state)
            elif isinstance(stmt,ast.Assign):
                if len(stmt.targets)!=1 or not isinstance(stmt.targets[0],ast.Name):
                    raise ValueError('unsupported assignment')
                _validate_expression(stmt.value,current,functions,state)
                name_=stmt.targets[0].id
                current.add(name_);assigned.add(name_)
            elif isinstance(stmt,ast.If):
                _validate_expression(stmt.test,current,functions,state)
                then_scope=set(current);then_assigned=set()
                block(stmt.body,then_scope,then_assigned)
                else_scope=set(current);else_assigned=set()
                block(stmt.orelse,else_scope,else_assigned)
                current.update(then_scope);current.update(else_scope)
                assigned.update(then_assigned);assigned.update(else_assigned)
            elif isinstance(stmt,ast.For):
                if stmt.orelse or not isinstance(stmt.target,ast.Name):
                    raise ValueError('unsupported loop')
                _validate_expression(stmt.iter,current,functions,state)
                child=set(current)|{stmt.target.id}
                loop_assigned=set()
                block(stmt.body,child,loop_assigned)
                current.update(child);assigned.update(loop_assigned)
            elif isinstance(stmt,ast.While):
                if stmt.orelse:
                    raise ValueError('unsupported loop')
                _validate_expression(stmt.test,current,functions,state)
                child=set(current)
                loop_assigned=set()
                block(stmt.body,child,loop_assigned)
                current.update(child);assigned.update(loop_assigned)
            elif isinstance(stmt,ast.Raise):
                if stmt.cause is not None or not isinstance(stmt.exc,ast.Call):
                    raise ValueError('unsupported raise')
                exc=stmt.exc
                if (not isinstance(exc.func,ast.Name) or exc.func.id not in _SAFE_EXCEPTIONS
                        or exc.keywords):
                    raise ValueError('unsupported raise')
                for arg in exc.args:_validate_expression(arg,current,functions,state)
            elif isinstance(stmt,ast.Pass):
                pass
            else:
                raise ValueError('unsupported statement')
    try:
        block(_docstring_body(node.body),set(scope),set())
        return True
    except ValueError:
        return False

def constant_value(node,env=None):
    env=dict(env or {})
    if len(env)>32: raise ValueError('constant environment bound')
    for value in env.values(): bounded(value)
    if sum(1 for _ in ast.walk(node))>MAX_NODES: raise ValueError('expression node bound')
    validate_expression(node,set(env))
    return bounded(evaluate(node,env,[MAX_FUEL]))

def validate_function(node,name=None,params=None,globals_scope=None,globals_=None,helpers=None):
    if globals_ is not None and globals_scope is None: globals_scope=set(globals_.keys())
    if globals_scope is None: globals_scope=set()
    if helpers is None: helpers={}
    if params is None: params=[arg.arg for arg in node.args.args]
    actual_name=name if name is not None else node.name
    state={'nodes':0,'validated':set(),'stack':(actual_name,),'globals_scope':set(globals_scope)}
    if not _validate_function(node,actual_name,params,set(globals_scope),helpers,state):
        raise ValueError('unsupported function structure')
    return True

def evaluate_function(fdef,args,globals_,fuel,functions=None,depth=0,stack=()):
    if depth>MAX_CALL_DEPTH: raise ValueError('call depth')
    env=dict(globals_ or {})
    env.update(zip([arg.arg for arg in fdef.args.args],args))
    functions=functions or {}

    def block(stmts):
        nonlocal fuel
        for stmt in stmts:
            fuel[0]-=1
            if fuel[0]<0: raise ValueError('budget')
            if isinstance(stmt,ast.Return):
                return (True,evaluate(stmt.value,env,fuel,functions,depth,stack,globals_) if stmt.value is not None else None)
            if isinstance(stmt,ast.Assign):
                env[stmt.targets[0].id]=bounded(evaluate(stmt.value,env,fuel,functions,depth,stack,globals_))
            elif isinstance(stmt,ast.If):
                test=evaluate(stmt.test,env,fuel,functions,depth,stack,globals_)
                returned,value=block(stmt.body if test else stmt.orelse)
                if returned: return (True,value)
            elif isinstance(stmt,ast.For):
                values=evaluate(stmt.iter,env,fuel,functions,depth,stack,globals_)
                if type(values) not in (list,tuple) or len(values)>MAX_SEQ: raise ValueError('iteration bound')
                for item in values:
                    fuel[0]-=1
                    if fuel[0]<0: raise ValueError('budget')
                    env[stmt.target.id]=bounded(item)
                    returned,value=block(stmt.body)
                    if returned: return (True,value)
            elif isinstance(stmt,ast.While):
                iterations=0
                while evaluate(stmt.test,env,fuel,functions,depth,stack,globals_):
                    iterations+=1
                    if iterations>MAX_LOOP_ITERATIONS: raise ValueError('iteration bound')
                    fuel[0]-=1
                    if fuel[0]<0: raise ValueError('budget')
                    returned,value=block(stmt.body)
                    if returned: return (True,value)
            elif isinstance(stmt,ast.Raise):
                exc=stmt.exc
                if isinstance(exc,ast.Call) and isinstance(exc.func,ast.Name):
                    exc_name=exc.func.id
                elif isinstance(exc,ast.Name):
                    exc_name=exc.id
                else:
                    exc_name=''
                raise GuardRaised(exc_name)
            elif isinstance(stmt,ast.Pass):
                pass
            elif (isinstance(stmt,ast.Expr) and isinstance(stmt.value,ast.Constant)
                    and type(stmt.value.value) is str):
                pass
            else:
                raise ValueError('unsupported statement')
        return (False,None)
    returned,value=block(fdef.body)
    return value if returned else None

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

def verify_function(source,name,params,cases,constants=None,helpers=None,stringified_cases=(),raise_cases=(),substring_cases=()):
    if not isinstance(source,str) or len(source)>8192: return False
    try:
        if (type(cases) not in (list,tuple) or type(stringified_cases) not in (list,tuple) or
                type(raise_cases) not in (list,tuple) or type(substring_cases) not in (list,tuple)): return False
        if not 1<=len(cases)+len(stringified_cases)+len(raise_cases)+len(substring_cases)<=128: return False
        globals_=dict(constants or {})
        for value in globals_.values(): bounded(value)
        tree=ast.parse(source)
        if sum(1 for _ in ast.walk(tree))>MAX_NODES*2 or len(tree.body)!=1: return False
        compile(tree,'<proposal>','exec',dont_inherit=True)
        f=tree.body[0]
        if type(f) is not ast.FunctionDef or f.name!=name: return False
        helpers=dict(helpers or {})
        if name in helpers: helpers.pop(name,None)
        validate_function(f,name,params,set(globals_),helpers=helpers)
        for values,expected in cases:
            if type(values) not in (list,tuple) or len(values)!=len(params): return False
            for v in values: bounded(v)
            bounded(expected)
            value=evaluate_function(f,values,globals_,[MAX_FUEL],helpers,0,(name,))
            if not exact(value,expected): return False
        for values,expected in stringified_cases:
            if type(values) not in (list,tuple) or len(values)!=len(params): return False
            for v in values: bounded(v)
            if type(expected) is not str: return False
            bounded(expected)
            value=evaluate_function(f,values,globals_,[MAX_FUEL],helpers,0,(name,))
            if type(value) not in (str,int,bool,type(None),PurePosixPath): return False
            text=str(value)
            bounded(text)
            if text!=expected: return False
        for values,exception_name in raise_cases:
            if type(values) not in (list,tuple) or len(values)!=len(params): return False
            if type(exception_name) is not str or exception_name not in _SAFE_EXCEPTIONS: return False
            for v in values: bounded(v)
            try:
                evaluate_function(f,values,globals_,[MAX_FUEL],helpers,0,(name,))
            except GuardRaised as raised:
                if raised.name!=exception_name: return False
            else:
                return False
        for values,substrings in substring_cases:
            if type(values) not in (list,tuple) or len(values)!=len(params): return False
            if type(substrings) not in (list,tuple) or not 1<=len(substrings)<=8: return False
            for v in values: bounded(v)
            for substring in substrings:
                if type(substring) is not str or not substring: return False
                bounded(substring)
            value=evaluate_function(f,values,globals_,[MAX_FUEL],helpers,0,(name,))
            if type(value) is not str: return False
            bounded(value)
            if any(substring not in value for substring in substrings): return False
        return True
    except (GuardRaised,SyntaxError,ValueError,TypeError,KeyError,ArithmeticError,IndexError,RecursionError): return False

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
