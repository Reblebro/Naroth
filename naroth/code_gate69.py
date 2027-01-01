"""Bounded AST interpreter for pure Python return expressions and small pure functions.
It never executes repository code or generated code.
"""
import ast
import copy
import html
import json
import operator
import unicodedata
import re as _re_mod
import os as _os_mod
import datetime as _datetime_mod
import hashlib as _hashlib_mod
from pathlib import PurePosixPath

MAX_INT=(1<<256)-1
MAX_SEQ=128
MAX_TEXT=1024
class _BreakLoop(Exception):
    pass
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
import ast as _ast_mod
def _path_join(left,right):
    """Join a path with one segment, and refuse every other division."""
    if type(left) is not PurePosixPath or type(right) not in (str,PurePosixPath):
        raise ValueError('unsupported division')
    if type(right) is str and ('\x00' in right or len(right)>MAX_TEXT):
        raise ValueError('path segment bound')
    try:
        return left/right
    except (TypeError,ValueError,OSError) as error:
        raise ValueError('path join failed') from error


SAFE_GLOBALS={'int':int,'str':str,'bool':bool,'list':list,'tuple':tuple,'type':type,
              'PurePosixPath':PurePosixPath,'frozenset':frozenset,'ast':_ast_mod,
              're':_re_mod,'unicodedata':unicodedata,'os':_os_mod}
_SAFE_TYPE_OBJECTS=frozenset((int,str,bool,list,tuple,dict,set,frozenset,PurePosixPath,_ast_mod.FunctionDef,_ast_mod.AsyncFunctionDef))
_SAFE_EXCEPTIONS={'ValueError','TypeError','KeyError','IndexError','RuntimeError','ZeroDivisionError'}
_UNICODE_CALLS={'combining':unicodedata.combining,'category':unicodedata.category,
                'east_asian_width':unicodedata.east_asian_width}
_AST_ATTRS={'FunctionDef':_ast_mod.FunctionDef,'AsyncFunctionDef':_ast_mod.AsyncFunctionDef,'parse':_ast_mod.parse}

class GuardRaised(Exception):
    """A bounded raise statement was reached while checking a candidate."""
    def __init__(self,name=''):
        super().__init__(name)
        self.name=name

class _BoundedCounter(dict):
    """A bounded counter mapping with a zero missing default."""
    def __missing__(self,key):
        return 0

class _BoundedDeque:
    """A bounded FIFO used only inside the evaluator."""
    def __init__(self,values):
        self.values=list(values[:MAX_SEQ])
    def __bool__(self):
        return bool(self.values)
    def append(self,value):
        if len(self.values)>=MAX_SEQ: raise ValueError('deque bound')
        self.values.append(value)
    def popleft(self):
        if not self.values: raise IndexError('empty deque')
        return self.values.pop(0)
    def __iter__(self):
        return iter(self.values)
    def __len__(self):
        return len(self.values)

def bounded(v,depth=0,budget=None):
    if budget is None: budget=[512]
    budget[0]-=1
    if budget[0]<0 or depth>4: raise ValueError('value complexity')
    if v is None: return None
    if type(v) in (bool,int):
        if abs(v)>MAX_INT: raise ValueError('integer outside supported bounds')
        return v
    if type(v) is float:
        if abs(v)>MAX_INT: raise ValueError('float outside supported bounds')
        return v
    if type(v) is str and len(v)<=MAX_TEXT: return v
    if type(v) in (list,tuple) and len(v)<=MAX_SEQ:
        for item in v: bounded(item,depth+1,budget)
        return v
    if type(v) in (set,frozenset) and len(v)<=MAX_SEQ:
        for item in v: bounded(item,depth+1,budget)
        return v
    if type(v) in (dict,_BoundedCounter) and len(v)<=MAX_SEQ:
        for key,value in v.items():
            bounded(key,depth+1,budget)
            bounded(value,depth+1,budget)
        return v
    if type(v) is _BoundedDeque:
        if len(v.values)>MAX_SEQ: raise ValueError('value complexity')
        for item in v.values: bounded(item,depth+1,budget)
        return v
    if type(v) is type and v in _SAFE_TYPE_OBJECTS: return v
    if type(v) is _re_mod.Pattern: return v
    if type(v) is _re_mod.RegexFlag: return v
    if type(v) is _re_mod.Match: return v
    if type(v) is PurePosixPath and len(str(v))<=MAX_TEXT: return v
    raise ValueError('value outside supported bounds')

def exact(a,b):
    if type(a) is not type(b): return False
    if type(a) in (list,tuple):
        return len(a)==len(b) and all(exact(x,y) for x,y in zip(a,b))
    if type(a) in (dict,_BoundedCounter):
        if type(b) not in (dict,_BoundedCounter) or len(a)!=len(b): return False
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
    if name=='dict':
        if not args: return {}
        if len(args)!=1 or type(args[0]) not in (list,tuple) or len(args[0])>MAX_SEQ:
            raise ValueError('dict constructor argument')
        result={}
        for item in args[0]:
            if type(item) not in (list,tuple) or len(item)!=2: raise ValueError('dict item')
            key,value=item
            bounded(key); bounded(value)
            if type(key) not in (str,int,bool) and key is not None: raise ValueError('unsupported dict key')
            result[key]=value
        return bounded(result)
    if name=='Counter':
        if args: raise ValueError('Counter arity')
        return bounded(_BoundedCounter())
    raise ValueError('unsupported constructor')

def _bind_target(target,item,env):
    if type(target) is ast.Name:
        env[target.id]=bounded(item)
        return
    if type(target) in (ast.Tuple,ast.List):
        if type(item) not in (list,tuple) or len(item)!=len(target.elts): raise ValueError('unpack mismatch')
        for left,right in zip(target.elts,item):
            if type(left) is not ast.Name: raise ValueError('unsupported unpack target')
            env[left.id]=bounded(right)
        return
    raise ValueError('unsupported target')

def _html_escape_call(node):
    return (type(node) is ast.Call and type(node.func) is ast.Attribute and
            type(node.func.value) is ast.Name and node.func.value.id=='html' and
            node.func.attr=='escape')

def _json_dumps_call(node):
    return (type(node) is ast.Call and type(node.func) is ast.Attribute and
            type(node.func.value) is ast.Name and node.func.value.id=='json' and
            node.func.attr=='dumps')

def _json_dumps_options(node):
    options={}
    seen=set()
    for keyword in node.keywords:
        if keyword.arg in seen or keyword.arg not in ('sort_keys','ensure_ascii','separators','indent'):
            raise ValueError('unsupported json argument')
        seen.add(keyword.arg)
        value=keyword.value
        if keyword.arg in ('sort_keys','ensure_ascii'):
            if type(value) is not ast.Constant or type(value.value) is not bool:
                raise ValueError('unsupported json argument')
            options[keyword.arg]=value.value
        elif keyword.arg=='separators':
            if (type(value) not in (ast.Tuple,ast.List) or len(value.elts)!=2 or
                    not all(type(item) is ast.Constant and type(item.value) is str for item in value.elts)):
                raise ValueError('unsupported json argument')
            options['separators']=(bounded(value.elts[0].value),bounded(value.elts[1].value))
        elif type(value) is ast.Constant and value.value is None:
            options['indent']=None
        elif type(value) is ast.Constant and type(value.value) is int and 0<=value.value<=8:
            options['indent']=value.value
        else:
            raise ValueError('unsupported json argument')
    return options

def _str_encode_call(node):
    return (type(node) is ast.Call and type(node.func) is ast.Attribute and
            node.func.attr == 'encode' and len(node.args) == 1 and not node.keywords and
            type(node.args[0]) is ast.Constant and type(node.args[0].value) is str and
            node.args[0].value == 'utf-8')


def _hash_digest_call(node):
    return (type(node) is ast.Call and type(node.func) is ast.Attribute and
            node.func.attr == 'hexdigest' and len(node.args) == 0 and not node.keywords and
            type(node.func.value) is ast.Call and
            type(node.func.value.func) is ast.Attribute and
            type(node.func.value.func.value) is ast.Name and
            node.func.value.func.value.id == 'hashlib' and
            node.func.value.func.attr in ('md5', 'sha1', 'sha256', 'sha512') and
            len(node.func.value.args) == 1)



def _datetime_fromtimestamp_call(node):
    return (type(node) is ast.Call and type(node.func) is ast.Attribute and
            node.func.attr == 'fromtimestamp' and
            type(node.func.value) is ast.Attribute and
            node.func.value.attr == 'datetime' and
            type(node.func.value.value) is ast.Name and
            node.func.value.value.id == 'datetime')


def _datetime_strftime_call(node):
    return (type(node) is ast.Call and type(node.func) is ast.Attribute and
            node.func.attr == 'strftime' and len(node.args) == 1 and not node.keywords)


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
    if t is ast.BinOp and type(node.op) is ast.Div:
        return bounded(_path_join(ev(node.left),ev(node.right)))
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
        values=[]
        for n in node.elts:
            if isinstance(n,ast.Starred):
                value=ev(n.value)
                if type(value) not in (list,tuple,set,frozenset,str,_BoundedDeque):
                    raise ValueError('starred iterable')
                values.extend(list(value))
                if len(values)>MAX_SEQ: raise ValueError('literal bound')
            else:
                values.append(ev(n))
        if len(values)>MAX_SEQ: raise ValueError('literal bound')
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
    if t is ast.Attribute and isinstance(node.ctx,ast.Load) and node.attr in ('parts','name','suffix','stem'):
        value=ev(node.value)
        if type(value) is PurePosixPath: return bounded(getattr(value,node.attr))
        raise ValueError('unsupported attribute')
    if t is ast.Call and isinstance(node.func,ast.Attribute) and node.func.attr=='as_posix' and not node.args and not node.keywords:
        value=ev(node.func.value)
        if type(value) is PurePosixPath: return bounded(value.as_posix())
        raise ValueError('unsupported method')
    if t is ast.Call and isinstance(node.func,ast.Attribute) and node.func.attr=='isatty' and not node.args and not node.keywords:
        value=ev(node.func.value)
        return bounded(value.isatty())
    if t is ast.Attribute and isinstance(node.ctx,ast.Load) and isinstance(node.value,ast.Name) and node.value.id=='ast' and node.attr in _AST_ATTRS:
        return bounded(_AST_ATTRS[node.attr])
    if t is ast.Attribute and isinstance(node.ctx,ast.Load) and isinstance(node.value,ast.Name) and node.value.id=='re' and node.attr in {'I','IGNORECASE','M','MULTILINE','S','DOTALL','X','VERBOSE','A','ASCII','U','UNICODE','L','LOCALE'}:
        return bounded(getattr(_re_mod, node.attr))
    if t is ast.Attribute and isinstance(node.ctx,ast.Load) and isinstance(node.value,ast.Name) and node.value.id=='os':
        return bounded(getattr(_os_mod, node.attr))
    if t is ast.Call and _html_escape_call(node):
        if len(node.args)!=1 or 'html' in env: raise ValueError('unsupported html call')
        if len(node.keywords)>1: raise ValueError('unsupported html arguments')
        quote=True
        if node.keywords:
            keyword=node.keywords[0]
            if keyword.arg!='quote' or type(keyword.value) is not ast.Constant or type(keyword.value.value) is not bool:
                raise ValueError('unsupported html argument')
            quote=keyword.value.value
        text=ev(node.args[0])
        if type(text) is not str: raise ValueError('html text argument')
        return bounded(html.escape(text,quote=quote))
    if t is ast.Call and _json_dumps_call(node):
        if len(node.args)!=1 or 'json' in env: raise ValueError('unsupported json call')
        options=_json_dumps_options(node)
        value=ev(node.args[0])
        bounded(value)
        try:
            result=json.dumps(value,**options)
        except (TypeError,ValueError,OverflowError,RecursionError):
            raise ValueError('unsupported json value')
        return bounded(result)
    if t is ast.Call and _hash_digest_call(node):
        if 'hashlib' in env: raise ValueError('unsupported hash call')
        algo = node.func.value.func.attr
        inner = node.func.value.args[0]
        if _str_encode_call(inner):
            text = ev(inner.func.value)
            if type(text) is not str: raise ValueError('hash text argument')
            data = text.encode('utf-8')
        else:
            value = ev(inner)
            if type(value) is str:
                data = value.encode('utf-8')
            elif type(value) is bytes:
                data = value
            else:
                raise ValueError('hash data argument')
        try:
            result = getattr(_hashlib_mod, algo)(data).hexdigest()
        except (TypeError,ValueError,OverflowError):
            raise ValueError('unsupported hash value')
        return bounded(result)
    if (t is ast.Call and _datetime_strftime_call(node) and
            _datetime_fromtimestamp_call(node.func.value)):
        if 'datetime' in env: raise ValueError('unsupported datetime call')
        ft = node.func.value
        if not ft.args: raise ValueError('unsupported datetime call')
        ts = ev(ft.args[0])
        if type(ts) not in (int,float,bool): raise ValueError('datetime timestamp argument')
        tz = None
        for kw in ft.keywords:
            if kw.arg == 'tz':
                tz_expr = kw.value
                if (type(tz_expr) is ast.Attribute and type(tz_expr.value) is ast.Attribute and
                        type(tz_expr.value.value) is ast.Name and tz_expr.value.value.id == 'datetime' and
                        tz_expr.value.attr == 'timezone' and tz_expr.attr == 'utc'):
                    tz = _datetime_mod.timezone.utc
                else:
                    tz = ev(tz_expr)
        try:
            dt = _datetime_mod.datetime.fromtimestamp(ts, tz=tz)
            fmt = ev(node.args[0])
            if type(fmt) is not str: raise ValueError('datetime format argument')
            result = dt.strftime(fmt)
        except (TypeError,ValueError,OverflowError,OSError):
            raise ValueError('unsupported datetime value')
        return bounded(result)
    if t is ast.Call and isinstance(node.func, ast.Name) and node.func.id == 'dict' and node.keywords:
        result = {}
        for kw in node.keywords:
            if kw.arg is None:
                raise ValueError('unsupported dict unpack')
            result[kw.arg] = ev(kw.value)
        for n in node.args:
            # positional dict() args are not supported with keywords
            raise ValueError('unsupported dict call')
        return bounded(result)
    if t is ast.Call and not node.keywords:
        f=node.func; args=[ev(arg) for arg in node.args]
        if type(f) is ast.Name:
            name=f.id
            if name=='deque' and len(args)==1:
                if type(args[0]) not in (list,tuple) or len(args[0])>MAX_SEQ: raise ValueError('deque argument')
                return bounded(_BoundedDeque([bounded(x) for x in args[0]]))
            if name=='Counter':
                return _construct_value(name,args)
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
            if name in ('frozenset','list','tuple','str','int','bool','PurePosixPath','dict'):
                return _construct_value(name,args)
            if name in ('re','unicodedata') and name in SAFE_GLOBALS and not args:
                return SAFE_GLOBALS[name]
            if name=='range': return bounded(_range_value(args))
            if name=='ord' and len(args)==1 and type(args[0]) is str and len(args[0])==1:
                return bounded(ord(args[0]))
            if name in ('min','max') and len(args) in (1,2) and name not in env:
                return bounded(FUN[name](*args))
            if name in FUN and len(args)==1 and name not in env:
                return bounded(FUN[name](args[0]))
            raise ValueError('unsupported call')
        if type(f) is ast.Attribute:
            attr=f.attr
            if (attr == 'format'):
                check(f.value)
                for n in args: check(n)
                for kw in node.keywords:
                    if kw.arg is None: raise ValueError('unsupported format call')
                    check(kw.value)
                return
            if (isinstance(f.value,ast.Name) and f.value.id=='unicodedata'
                    and attr in _UNICODE_CALLS and len(args)==1):
                value=args[0]
                if type(value) is not str or len(value)!=1: raise ValueError('unicode argument')
                return bounded(_UNICODE_CALLS[attr](value))
            if (isinstance(f.value,ast.Name) and f.value.id=='re'
                    and attr in {'I','IGNORECASE','M','MULTILINE','S','DOTALL','X','VERBOSE','A','ASCII','U','UNICODE','L','LOCALE'} and not args):
                return bounded(getattr(_re_mod, attr))
            if (isinstance(f.value,ast.Name) and f.value.id=='re'
                    and attr=='compile' and len(args)>=1 and len(args)<=2):
                pattern=args[0]
                flags=args[1] if len(args)==2 else 0
                if type(pattern) is not str: raise ValueError('re pattern argument')
                if type(flags) not in (int,bool,_re_mod.RegexFlag): raise ValueError('re flags argument')
                return bounded(_re_mod.compile(pattern, flags))
            if (isinstance(f.value,ast.Name) and f.value.id=='re'
                    and attr in ('sub','match','fullmatch','search') and len(args)>=2):
                # re.sub(pattern, repl, string) etc.
                pattern=args[0]; repl=args[1] if attr=='sub' else None
                string=args[2] if attr=='sub' else args[1]
                if attr=='sub':
                    if type(pattern) not in (str,_re_mod.Pattern): raise ValueError('re pattern argument')
                    if type(repl) is not str: raise ValueError('re replacement argument')
                    if type(string) is not str: raise ValueError('re string argument')
                    if type(pattern) is str:
                        return bounded(_re_mod.sub(pattern, repl, string))
                    return bounded(pattern.sub(repl, string))
                # match/fullmatch/search
                if type(pattern) not in (str,_re_mod.Pattern): raise ValueError('re pattern argument')
                if type(string) is not str: raise ValueError('re string argument')
                m = (_re_mod.match if attr=='match' else _re_mod.fullmatch if attr=='fullmatch' else _re_mod.search)(pattern, string)
                return m  # match objects are not bounded, but we return None-ish; actually return bool
            if attr=='sub' and len(args) in (2,3) and not (isinstance(f.value,ast.Name) and f.value.id=='re'):
                value=ev(f.value)
                if type(value) is _re_mod.Pattern:
                    repl=args[0]; string=args[1]
                    if type(repl) is not str or type(string) is not str: raise ValueError('sub arguments')
                    return bounded(value.sub(repl, string))
            if attr in ('match','fullmatch','search') and len(args)>=1 and not (isinstance(f.value,ast.Name) and f.value.id=='re'):
                value=ev(f.value)
                if type(value) is _re_mod.Pattern:
                    string=args[0]
                    if type(string) is not str: raise ValueError('match string argument')
                    return getattr(value, attr)(string)
            if attr=='end' and not args:
                value=ev(f.value)
                if type(value) is _re_mod.Match:
                    return bounded(value.end())
            if attr=='group' and len(args)<=1:
                value=ev(f.value)
                if type(value) is _re_mod.Match:
                    return bounded(value.group(*args))
            if attr in ('lstrip','rstrip') and len(args) in (0,1):
                value=ev(f.value)
                if type(value) is str:
                    return bounded(getattr(value, attr)(*args))
            if attr in ('strip','lower','upper') and not args:
                value=ev(f.value)
                if type(value) is str: return bounded(getattr(value,attr)())
            if attr=='replace' and len(args)==2:
                value=ev(f.value)
                if type(value) is str and type(args[0]) is str and type(args[1]) is str:
                    return bounded(value.replace(args[0],args[1]))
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
            if attr=='rsplit' and len(args) in (0,1,2):
                value=ev(f.value)
                if type(value) is str:
                    result=value.rsplit(*args) if args else value.rsplit()
                    if len(result)>MAX_SEQ: raise ValueError('rsplit bound')
                    return bounded(result)
            if attr=='splitlines' and not args:
                value=ev(f.value)
                if type(value) is str:
                    result=value.splitlines()
                    if len(result)>MAX_SEQ: raise ValueError('splitlines bound')
                    return bounded(result)
            if attr=='join' and len(args)==1:
                value=ev(f.value)
                parts=args[0]
                if type(value) is str and type(parts) in (str,list,tuple):
                    if len(parts)>MAX_SEQ: raise ValueError('join bound')
                    if all(type(item) is str for item in parts):
                        return bounded(value.join(parts))
            if attr=='get' and len(args) in (1,2):
                value=ev(f.value)
                if type(value) not in (dict,_BoundedCounter): raise ValueError('get receiver')
                key=args[0]
                if type(key) not in (str,int,bool) and key is not None: raise ValueError('invalid dict key')
                if key in value: return bounded(value[key])
                if len(args)==2: return bounded(args[1])
                return None
            if attr=='casefold' and not args:
                value=ev(f.value)
                if type(value) is str: return bounded(value.casefold())
            if attr in ('isupper','isdigit','islower','isalpha','isalnum','isspace') and not args:
                value=ev(f.value)
                if type(value) is str: return bounded(getattr(value,attr)())
            if attr=='is_absolute' and not args:
                value=ev(f.value)
                if type(value) is PurePosixPath: return value.is_absolute()
            if attr in ('items','values') and not args:
                value=ev(f.value)
                if type(value) in (dict,_BoundedCounter):
                    return bounded(tuple(value.items() if attr=='items' else value.values()))
            if attr=='append' and len(args)==1:
                value=ev(f.value)
                if type(value) is list:
                    value.append(bounded(args[0]))
                    if len(value)>MAX_SEQ: raise ValueError('list bound')
                    return None
                if type(value) is _BoundedDeque:
                    value.append(bounded(args[0]))
                    return None
            if attr=='popleft' and not args:
                value=ev(f.value)
                if type(value) is _BoundedDeque: return bounded(value.popleft())
            raise ValueError('unsupported method')
        raise ValueError('unsupported call')
    if t in (ast.ListComp,ast.GeneratorExp,ast.DictComp) and len(node.generators)==1:
        g=node.generators[0]
        if g.is_async or len(g.ifs)>2: raise ValueError('unsupported comprehension')
        if type(g.target) not in (ast.Name,ast.Tuple,ast.List): raise ValueError('unsupported comprehension target')
        values=ev(g.iter)
        if type(values) in (str,list,tuple):
            if len(values)>MAX_SEQ: raise ValueError('iteration bound')
        elif type(values) in (dict,_BoundedCounter):
            values=tuple(values.keys())
            if len(values)>MAX_SEQ: raise ValueError('iteration bound')
        else:
            raise ValueError('iteration bound')
        out=[] if t is not ast.DictComp else {}
        for item in values:
            scope=dict(env)
            _bind_target(g.target,copy.deepcopy(item),scope)
            if all(evaluate(x,scope,fuel,functions,depth,stack,globals_) for x in g.ifs):
                if t is ast.DictComp:
                    key=bounded(evaluate(node.key,scope,fuel,functions,depth,stack,globals_))
                    value=bounded(evaluate(node.value,scope,fuel,functions,depth,stack,globals_))
                    if type(key) not in (str,int,bool) and key is not None: raise ValueError('unsupported dict key')
                    if len(out)>=MAX_SEQ: raise ValueError('literal bound')
                    out[key]=value
                else:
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
    if t is ast.BinOp and type(node.op) is ast.Div:
        check(node.left);check(node.right);return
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
    if t is ast.Compare and node.ops and all(type(op) in CMP_OPS for op in node.ops):
        check(node.left)
        for op in node.ops:
            if type(op) not in CMP_OPS:
                raise ValueError('unsupported comparison operator')
        for n in node.comparators:
            check(n)
        return
    if t in (ast.List,ast.Tuple,ast.Set):
        if len(node.elts)>MAX_SEQ:raise ValueError('literal bound')
        for n in node.elts:
            if isinstance(n,ast.Starred):
                if not isinstance(n.ctx,ast.Load): raise ValueError('unsupported starred context')
                check(n.value)
            else:check(n)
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
    if (t is ast.Attribute and isinstance(node.ctx, ast.Load) and isinstance(node.value, ast.Name)
            and node.value.id in scope and not node.attr.startswith('_')):
        check(node.value)
        return
    if t is ast.Attribute and isinstance(node.ctx,ast.Load) and node.attr=='parts':
        check(node.value);return
    if t is ast.Attribute and isinstance(node.ctx,ast.Load) and isinstance(node.value,ast.Name) and node.value.id=='ast' and node.attr in _AST_ATTRS:
        return
    if t is ast.Attribute and isinstance(node.ctx,ast.Load) and isinstance(node.value,ast.Name) and node.value.id=='re' and node.attr in {'I','IGNORECASE','M','MULTILINE','S','DOTALL','X','VERBOSE','A','ASCII','U','UNICODE','L','LOCALE'}:
        return
    if t is ast.Attribute and isinstance(node.ctx,ast.Load) and isinstance(node.value,ast.Name) and node.value.id=='os':
        return
    if t is ast.Call and _html_escape_call(node):
        if 'html' in scope or len(node.args)!=1 or len(node.keywords)>1: raise ValueError('unsupported expression structure')
        if node.keywords and (node.keywords[0].arg!='quote' or type(node.keywords[0].value) is not ast.Constant or type(node.keywords[0].value.value) is not bool):
            raise ValueError('unsupported expression structure')
        check(node.args[0]);return
    if t is ast.Call and _hash_digest_call(node):
        if 'hashlib' in scope: raise ValueError('unsupported expression structure')
        inner = node.func.value.args[0]
        if _str_encode_call(inner):
            check(inner.func.value)
        else:
            check(inner)
        return
    if (t is ast.Call and _datetime_strftime_call(node) and
            _datetime_fromtimestamp_call(node.func.value)):
        if 'datetime' in scope: raise ValueError('unsupported expression structure')
        ft = node.func.value
        check(ft.args[0])
        for kw in ft.keywords:
            if kw.arg == 'tz' and not (type(kw.value) is ast.Attribute and type(kw.value.value) is ast.Attribute and
                    type(kw.value.value.value) is ast.Name and kw.value.value.value.id == 'datetime' and
                    kw.value.value.attr == 'timezone' and kw.value.attr == 'utc'):
                check(kw.value)
        check(node.args[0])
        return
    if t is ast.Call and _json_dumps_call(node):
        if 'json' in scope or len(node.args)!=1: raise ValueError('unsupported expression structure')
        _json_dumps_options(node)
        check(node.args[0]);return
    if t is ast.Call and isinstance(node.func, ast.Name) and node.func.id == 'dict' and node.keywords:
        for kw in node.keywords:
            if kw.arg is None:
                raise ValueError('unsupported dict unpack')
            _validate_expression(kw.value, scope, functions, state)
        for n in node.args:
            _validate_expression(n, scope, functions, state)
        return
    if t is ast.Call and isinstance(node.func, ast.Attribute) and node.func.attr == 'format':
        f = node.func
        check(f.value)
        for n in node.args: check(n)
        for kw in node.keywords:
            if kw.arg is None: raise ValueError('unsupported format call')
            check(kw.value)
        return
    if t is ast.Call and not node.keywords:
        f=node.func
        if type(f) is ast.Name:
            name=f.id; args=node.args
            if name in ('min','max') and len(args) in (1,2):
                for n in args:check(n)
                return
            if name in FUN and len(args)==1:
                check(args[0]);return
            if name=='deque' and len(args)==1:
                check(args[0]);return
            if name=='Counter' and not args:
                return
            if name=='dict' and len(args) in (0,1):
                for n in args:check(n)
                return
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
            # Repo-local helper call: module.helper(...) where module is a repo scan entry.
            if isinstance(f.value, ast.Name) and not attr.startswith('_') and node.keywords == []:
                module_name = f.value.id
                helper = None
                dotted = module_name + '.' + attr
                if isinstance(functions, dict):
                    if dotted in functions and isinstance(functions[dotted], ast.FunctionDef):
                        helper = functions[dotted]
                    elif (module_name in functions and isinstance(functions[module_name], dict)
                          and attr in functions[module_name]
                          and isinstance(functions[module_name][attr], ast.FunctionDef)):
                        helper = functions[module_name][attr]
                if helper is not None:
                    if len(args) != len(helper.args.args):
                        raise ValueError('helper arity')
                    for n in args:
                        _validate_expression(n, scope, functions, state)
                    _validate_repo_helper(dotted, helper, functions, state.get("globals_scope", set()), state)
                    return
            if (attr == 'format'):
                check(f.value)
                for n in args: check(n)
                for kw in node.keywords:
                    if kw.arg is None: raise ValueError('unsupported format call')
                    check(kw.value)
                return
            if (isinstance(f.value,ast.Name) and f.value.id=='unicodedata'
                    and attr in _UNICODE_CALLS and len(args)==1):
                check(args[0]);return
            if attr in ('strip','lower','upper') and not args:
                check(f.value);return
            if attr in ('startswith','endswith') and len(args)==1:
                check(f.value);check(args[0]);return
            if attr=='bit_length' and not args:
                check(f.value);return
            if attr=='isatty' and not args:
                check(f.value);return
            if attr=='split' and len(args) in (0,1):
                check(f.value)
                for n in args:check(n)
                return
            if attr=='splitlines' and not args:
                check(f.value);return
            if attr=='join' and len(args)==1:
                check(f.value);check(args[0]);return
            if attr=='get' and len(args) in (1,2):
                check(f.value)
                for n in args:check(n)
                return
            if attr=='is_absolute' and not args:
                check(f.value);return
            if attr=='as_posix' and not args:
                check(f.value);return
            if attr in ('items','values') and not args:
                check(f.value);return
            if isinstance(f.value,ast.Name) and f.value.id=='re' and attr in {'I','IGNORECASE','M','MULTILINE','S','DOTALL','X','VERBOSE','A','ASCII','U','UNICODE','L','LOCALE'}:
                return
            if isinstance(f.value,ast.Name) and f.value.id=='re' and attr=='compile':
                for n in args: check(n)
                for kw in node.keywords: check(kw.value)
                return
            if attr in ('match','fullmatch','search','sub') and len(args)>=1:
                check(f.value)
                for n in args: check(n)
                return
            if attr=='end' and not args:
                check(f.value);return
            if attr in ('lstrip','rstrip') and len(args) in (0,1):
                check(f.value)
                for n in args: check(n)
                return
            if attr=='group' and len(args)<=1:
                check(f.value)
                for n in args: check(n)
                return
            if attr=='append' and len(args)==1:
                check(f.value);check(args[0]);return
            if attr=='popleft' and not args:
                check(f.value);return
        raise ValueError('unsupported expression structure')
    if t in (ast.ListComp,ast.GeneratorExp,ast.DictComp) and len(node.generators)==1:
        g=node.generators[0]
        if g.is_async or len(g.ifs)>2:raise ValueError('unsupported comprehension')
        if type(g.target) is ast.Name:
            names={g.target.id}
        elif type(g.target) in (ast.Tuple,ast.List) and g.target.elts and all(type(x) is ast.Name for x in g.target.elts):
            names={x.id for x in g.target.elts}
        else:
            raise ValueError('unsupported comprehension')
        check(g.iter)
        child=scope|names
        for n in g.ifs:_validate_expression(n,child,functions,state)
        if t is ast.DictComp:
            _validate_expression(node.key,child,functions,state)
            _validate_expression(node.value,child,functions,state)
        else:
            _validate_expression(node.elt,child,functions,state)
        return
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
        raise ValueError('unsupported helper structure')
    state['stack']=state['stack'][:-1]
    state['validated'].add(name)

def _validate_repo_helper(name, helper, functions, globals_scope, state):
    if name in state.get('validated', set()):
        return
    if name in state.get('stack', ()):
        raise ValueError('recursive or deep helper')
    if len(state.get('stack', ())) >= 2:
        raise ValueError('helper depth cap')
    if not isinstance(helper, ast.FunctionDef):
        raise ValueError('unsupported helper shape')
    if isinstance(functions, dict):
        functions[name] = helper
    repo_globals = getattr(helper, '_repo_globals', None)
    if repo_globals is None:
        repo_globals = globals_scope
    repo_exceptions = getattr(helper, '_repo_exceptions', ())
    saved_exceptions = state.get('exceptions', _SAFE_EXCEPTIONS)
    state['exceptions'] = _allowed_exceptions(repo_exceptions)
    state['stack'] = state.get('stack', ()) + (name,)
    params = [arg.arg for arg in helper.args.args]
    ok = _validate_function(helper, name.split('.')[-1], params, set(repo_globals), functions, state)
    state['stack'] = state['stack'][:-1]
    state['exceptions'] = saved_exceptions
    if not ok:
        raise ValueError('unsupported helper structure')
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
    if args.posonlyargs or args.vararg or args.kwarg:
        return False
    if [arg.arg for arg in args.args] + [arg.arg for arg in args.kwonlyargs] != list(params):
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
                if len(stmt.targets)!=1:
                    raise ValueError('unsupported assignment')
                target=stmt.targets[0]
                _validate_expression(stmt.value,current,functions,state)
                if isinstance(target,ast.Name):
                    current.add(target.id);assigned.add(target.id)
                elif isinstance(target,ast.Subscript) and isinstance(target.value,ast.Name):
                    _validate_expression(target.value,current,functions,state)
                    _validate_expression(target.slice,current,functions,state)
                else:
                    raise ValueError('unsupported assignment')
            elif isinstance(stmt,ast.AnnAssign):
                if stmt.value is not None:
                    _validate_expression(stmt.value,current,functions,state)
                if isinstance(stmt.target,ast.Name):
                    current.add(stmt.target.id);assigned.add(stmt.target.id)
                elif isinstance(stmt.target,ast.Subscript) and isinstance(stmt.target.value,ast.Name):
                    _validate_expression(stmt.target.value,current,functions,state)
                    _validate_expression(stmt.target.slice,current,functions,state)
                else:
                    raise ValueError('unsupported assignment')
            elif isinstance(stmt,ast.AugAssign):
                if type(stmt.op) not in BIN: raise ValueError('unsupported augmented assignment')
                if isinstance(stmt.target,ast.Name):
                    if stmt.target.id not in current: raise ValueError('unknown augmented target')
                elif isinstance(stmt.target,ast.Subscript) and isinstance(stmt.target.value,ast.Name):
                    _validate_expression(stmt.target.value,current,functions,state)
                    _validate_expression(stmt.target.slice,current,functions,state)
                else:
                    raise ValueError('unsupported augmented assignment')
                _validate_expression(stmt.value,current,functions,state)
            elif isinstance(stmt,ast.If):
                _validate_expression(stmt.test,current,functions,state)
                then_scope=set(current);then_assigned=set()
                block(stmt.body,then_scope,then_assigned)
                else_scope=set(current);else_assigned=set()
                block(stmt.orelse,else_scope,else_assigned)
                current.update(then_scope);current.update(else_scope)
                assigned.update(then_assigned);assigned.update(else_assigned)
            elif isinstance(stmt,ast.For):
                if stmt.orelse: raise ValueError('unsupported loop')
                if isinstance(stmt.target,ast.Name):
                    target_names={stmt.target.id}
                elif type(stmt.target) in (ast.Tuple,ast.List) and stmt.target.elts and all(type(x) is ast.Name for x in stmt.target.elts):
                    target_names={x.id for x in stmt.target.elts}
                else:
                    raise ValueError('unsupported loop')
                _validate_expression(stmt.iter,current,functions,state)
                child=set(current)|target_names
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
            elif isinstance(stmt,ast.Expr):
                if not isinstance(stmt.value,ast.Call):
                    raise ValueError('unsupported expression statement')
                _validate_expression(stmt.value,current,functions,state)
            elif isinstance(stmt,ast.Raise):
                if stmt.cause is not None or not isinstance(stmt.exc,ast.Call):
                    raise ValueError('unsupported raise')
                exc=stmt.exc
                allowed=state.get('exceptions',_SAFE_EXCEPTIONS)
                if (not isinstance(exc.func,ast.Name) or (exc.func.id not in _SAFE_EXCEPTIONS and exc.func.id not in allowed)
                        or exc.keywords):
                    raise ValueError('unsupported raise')
                for arg in exc.args:_validate_expression(arg,current,functions,state)
            elif isinstance(stmt,ast.Pass):
                pass
            elif isinstance(stmt,ast.Break):
                pass
            elif isinstance(stmt,ast.Try):
                block(stmt.body,current,assigned)
                for handler in stmt.handlers:
                    handler_scope=set(current)
                    handler_assigned=set()
                    block(handler.body,handler_scope,handler_assigned)
                block(stmt.orelse,current,assigned)
                block(stmt.finalbody,current,assigned)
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

def _allowed_exceptions(extra=()):
    return set(_SAFE_EXCEPTIONS)|{name for name in (extra or ()) if isinstance(name,str) and name.isidentifier()}

def validate_function(node,name=None,params=None,globals_scope=None,globals_=None,helpers=None,extra_exceptions=()):
    if globals_ is not None and globals_scope is None: globals_scope=set(globals_.keys())
    if globals_scope is None: globals_scope=set()
    if helpers is None: helpers={}
    if params is None: params=[arg.arg for arg in node.args.args]
    actual_name=name if name is not None else node.name
    state={'nodes':0,'validated':set(),'stack':(actual_name,),'globals_scope':set(globals_scope),
           'exceptions':_allowed_exceptions(extra_exceptions)}
    if not _validate_function(node,actual_name,params,set(globals_scope),helpers,state):
        raise ValueError('unsupported function structure')
    return True

def evaluate_function(fdef,args,globals_,fuel,functions=None,depth=0,stack=()):
    if depth>MAX_CALL_DEPTH: raise ValueError('call depth')
    env=copy.deepcopy(dict(globals_ or {}))
    env.update(zip([arg.arg for arg in fdef.args.args] + [arg.arg for arg in fdef.args.kwonlyargs], copy.deepcopy(list(args))))
    functions=functions or {}

    def assign_target(target,value):
        value=bounded(value)
        if isinstance(target,ast.Name):
            env[target.id]=value
            return
        if isinstance(target,ast.Subscript) and isinstance(target.value,ast.Name):
            container=env.get(target.value.id)
            if type(container) not in (dict,_BoundedCounter,list): raise ValueError('unsupported assignment target')
            index=evaluate(target.slice,env,fuel,functions,depth,stack,globals_)
            if type(container) in (dict,_BoundedCounter):
                if type(index) not in (str,int,bool) and index is not None: raise ValueError('invalid dict key')
                container[index]=value
            else:
                if type(index) not in (int,bool): raise ValueError('invalid list index')
                container[index]=value
            return
        raise ValueError('unsupported assignment')

    def apply_binop(op,left,right):
        if type(op) is ast.Div:
            return bounded(_path_join(left,right))
        if type(left) is str and type(right) is str and type(op) is ast.Add:
            return bounded(left+right)
        if type(op) is ast.Add and type(left) in (list,tuple) and type(right) is type(left):
            return bounded(left+right)
        if type(op) is ast.Mult:
            seq,count=(left,right) if type(left) in (list,tuple,str) and type(right) in (int,bool) else ((right,left) if type(right) in (list,tuple,str) and type(left) in (int,bool) else (None,None))
            if seq is not None:
                if count<=0 or not seq: return bounded(seq[:0])
                cap=MAX_TEXT if type(seq) is str else MAX_SEQ
                if count>cap//len(seq): raise ValueError('sequence repetition bound')
                return bounded(seq*count)
        if type(left) not in (int,bool) or type(right) not in (int,bool): raise ValueError('non-integer')
        return bounded(BIN[type(op)](left,right))

    def block(stmts):
        nonlocal fuel
        for stmt in stmts:
            fuel[0]-=1
            if fuel[0]<0: raise ValueError('budget')
            if isinstance(stmt,ast.Return):
                return (True,evaluate(stmt.value,env,fuel,functions,depth,stack,globals_) if stmt.value is not None else None)
            if isinstance(stmt,ast.Expr):
                evaluate(stmt.value,env,fuel,functions,depth,stack,globals_)
            elif isinstance(stmt,ast.Assign):
                target=stmt.targets[0]
                value=evaluate(stmt.value,env,fuel,functions,depth,stack,globals_)
                assign_target(target,value)
            elif isinstance(stmt,ast.AnnAssign):
                if stmt.value is not None:
                    value=evaluate(stmt.value,env,fuel,functions,depth,stack,globals_)
                    assign_target(stmt.target,value)
            elif isinstance(stmt,ast.AugAssign):
                if isinstance(stmt.target,ast.Name):
                    if stmt.target.id not in env: raise ValueError('unknown augmented target')
                    old=bounded(env[stmt.target.id])
                elif isinstance(stmt.target,ast.Subscript) and isinstance(stmt.target.value,ast.Name):
                    container=env.get(stmt.target.value.id)
                    if type(container) not in (dict,_BoundedCounter,list): raise ValueError('unsupported augmented target')
                    index=evaluate(stmt.target.slice,env,fuel,functions,depth,stack,globals_)
                    if type(container) in (dict,_BoundedCounter):
                        if type(index) not in (str,int,bool) and index is not None: raise ValueError('invalid dict key')
                    elif type(index) not in (int,bool): raise ValueError('invalid list index')
                    old=bounded(container[index])
                else:
                    raise ValueError('unsupported augmented assignment')
                value=bounded(evaluate(stmt.value,env,fuel,functions,depth,stack,globals_))
                updated=apply_binop(stmt.op,old,value)
                assign_target(stmt.target,updated)
            elif isinstance(stmt,ast.If):
                test=evaluate(stmt.test,env,fuel,functions,depth,stack,globals_)
                returned,value=block(stmt.body if test else stmt.orelse)
                if returned: return (True,value)
            elif isinstance(stmt,ast.For):
                values=evaluate(stmt.iter,env,fuel,functions,depth,stack,globals_)
                if type(values) in (str,list,tuple):
                    if len(values)>MAX_SEQ: raise ValueError('iteration bound')
                elif type(values) in (dict,_BoundedCounter):
                    values=tuple(values.keys())
                    if len(values)>MAX_SEQ: raise ValueError('iteration bound')
                else:
                    raise ValueError('iteration bound')
                for item in values:
                    fuel[0]-=1
                    if fuel[0]<0: raise ValueError('budget')
                    _bind_target(stmt.target,copy.deepcopy(item),env)
                    try:
                        returned,value=block(stmt.body)
                    except _BreakLoop:
                        break
                    if returned: return (True,value)
            elif isinstance(stmt,ast.While):
                iterations=0
                while evaluate(stmt.test,env,fuel,functions,depth,stack,globals_):
                    iterations+=1
                    if iterations>MAX_LOOP_ITERATIONS: raise ValueError('iteration bound')
                    fuel[0]-=1
                    if fuel[0]<0: raise ValueError('budget')
                    try:
                        returned,value=block(stmt.body)
                    except _BreakLoop:
                        break
                    if returned: return (True,value)
            elif isinstance(stmt,ast.Try):
                try:
                    returned,value=block(stmt.body)
                    if returned: return (True,value)
                    returned,value=block(stmt.orelse)
                    if returned: return (True,value)
                except Exception:
                    for handler in stmt.handlers:
                        returned,value=block(handler.body)
                        if returned: return (True,value)
                        break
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
            elif isinstance(stmt,ast.Break):
                raise _BreakLoop()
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
        if [x.arg for x in a.args]!=list(args): return False
        body=list(f.body)
        if body and isinstance(body[0],ast.Expr) and isinstance(body[0].value,ast.Constant) and type(body[0].value.value) is str:
            body=body[1:]
        # Single-return shape (existing).
        single_return = (len(body)==1 and isinstance(body[0],ast.Return) and body[0].value is not None)
        # Guard-return shape: one leading `if <cond>: return <expr>` then `return <expr>`.
        guard_return = (len(body)==2 and isinstance(body[0],ast.If)
                        and not body[0].orelse and len(body[0].body)==1
                        and isinstance(body[0].body[0],ast.Return) and body[0].body[0].value is not None
                        and isinstance(body[1],ast.Return) and body[1].value is not None)
        if not (single_return or guard_return): return False
        if single_return:
            validate_expression(f.body if False else body[0].value,set(args)|set(globals_))
        else:
            validate_expression(body[0].test,set(args)|set(globals_))
            validate_expression(body[0].body[0].value,set(args)|set(globals_))
            validate_expression(body[1].value,set(args)|set(globals_))
        for values,expected in cases:
            if type(values) not in (list,tuple) or len(values)!=len(args): return False
            for v in values: bounded(v)
            bounded(expected)
            if single_return:
                env=dict(globals_); env.update(zip(args,values))
                value=evaluate(body[0].value,env,[MAX_FUEL])
            else:
                value=evaluate_function(f,values,globals_,[MAX_FUEL],{},0,(name,))
            if not exact(value,expected): return False
        return True
    except (SyntaxError,ValueError,TypeError,KeyError,ArithmeticError,IndexError,RecursionError): return False

def verify_function(source,name,params,cases,constants=None,helpers=None,stringified_cases=(),raise_cases=(),substring_cases=(),extra_exceptions=()):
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
        allowed_exceptions=_allowed_exceptions(extra_exceptions)
        validate_function(f,name,params,set(globals_),globals_,helpers,extra_exceptions)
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
            if type(exception_name) is not str or exception_name not in allowed_exceptions: return False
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
    except (GuardRaised,_BreakLoop,SyntaxError,ValueError,TypeError,KeyError,ArithmeticError,IndexError,RecursionError): return False

def _statement_replace_validate_stmt(stmt, scope, functions, state):
    """Validate one statement of the three kinds allowed by verify_statement_replace."""
    if isinstance(stmt, ast.Return) and stmt.value is not None:
        _validate_expression(stmt.value, scope, functions, state)
        return True
    if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
        _validate_expression(stmt.value, scope, functions, state)
        return True
    if isinstance(stmt, ast.If) and not stmt.orelse and len(stmt.body) == 1:
        _validate_expression(stmt.test, scope, functions, state)
        return _statement_replace_validate_stmt(stmt.body[0], scope, functions, state)
    if isinstance(stmt, ast.Expr):
        _validate_expression(stmt.value, scope, functions, state)
        return True
    return False


def _offset_in_source(source, lineno, col_offset):
    lines = source.split("\n")
    idx = 0
    for i in range(lineno - 1):
        idx += len(lines[i]) + 1
    idx += col_offset
    return idx


def verify_statement_replace(source, name, line, col, new_statement, params=None, cases=None,
                            constants=None, helpers=None, extra_exceptions=()):
    if not isinstance(source, str) or len(source) > 8192: return False
    if not isinstance(new_statement, str) or not new_statement.strip(): return False
    if cases is None: cases = []
    if params is None: params = None
    try:
        if type(cases) not in (list, tuple): return False
        globals_ = dict(constants or {})
        for value in globals_.values(): bounded(value)
        tree = ast.parse(source)
        if sum(1 for _ in ast.walk(tree)) > MAX_NODES * 2 or len(tree.body) != 1: return False
        compile(tree, "<proposal>", "exec", dont_inherit=True)
        f = tree.body[0]
        if type(f) is not ast.FunctionDef or f.name != name: return False
        if params is None:
            params = [arg.arg for arg in f.args.args]
        helpers = dict(helpers or {})
        if name in helpers: helpers.pop(name, None)
        allowed_exceptions = _allowed_exceptions(extra_exceptions)
        assigned = set()
        for _st in ast.walk(f):
            if isinstance(_st, ast.Assign):
                for _t in _st.targets:
                    if isinstance(_t, ast.Name):
                        assigned.add(_t.id)
            elif isinstance(_st, ast.AugAssign) and isinstance(_st.target, ast.Name):
                assigned.add(_st.target.id)
            elif isinstance(_st, ast.For) and isinstance(_st.target, ast.Name):
                assigned.add(_st.target.id)
        scope = set(params) | set(globals_) | set(SAFE_GLOBALS) | assigned
        # Find the exact statement starting at (line, col).
        target_stmt = None
        for _node in ast.walk(f):
            if isinstance(_node, ast.stmt) and getattr(_node, "lineno", None) == line and getattr(_node, "col_offset", None) == col:
                target_stmt = _node
                break
        if target_stmt is None: return False
        if not hasattr(target_stmt, "end_lineno") or not hasattr(target_stmt, "end_col_offset"):
            return False
        # Validate new_statement is a single statement of an allowed kind.
        new_tree = ast.parse(new_statement)
        if len(new_tree.body) != 1: return False
        new_stmt = new_tree.body[0]
        state = {"nodes": 0, "validated": set(), "stack": (), "globals_scope": set(scope),
                 "exceptions": allowed_exceptions}
        if not _statement_replace_validate_stmt(new_stmt, scope, None, state):
            return False
        # Rebuild with only that statement swapped.
        start = _offset_in_source(source, target_stmt.lineno, target_stmt.col_offset)
        end = _offset_in_source(source, target_stmt.end_lineno, target_stmt.end_col_offset)
        if not (0 <= start < end <= len(source)): return False
        new_source = source[:start] + new_statement + source[end:]
        # Parse swapped source; statement count must be unchanged.
        new_tree2 = ast.parse(new_source)
        if sum(1 for _ in ast.walk(new_tree2)) > MAX_NODES * 2 or len(new_tree2.body) != 1: return False
        compile(new_tree2, "<proposal>", "exec", dont_inherit=True)
        new_f = new_tree2.body[0]
        if type(new_f) is not ast.FunctionDef or new_f.name != name: return False
        if len(new_f.body) != len(f.body): return False
        # Full gate validation of the swapped function.
        validate_function(new_f, name, params, set(globals_), globals_, helpers, extra_exceptions)
        # Run cases.
        for values, expected in cases:
            if type(values) not in (list, tuple) or len(values) != len(params): return False
            for v in values: bounded(v)
            bounded(expected)
            value = evaluate_function(new_f, values, globals_, [MAX_FUEL], helpers, 0, (name,))
            if not exact(value, expected): return False
        return True
    except (GuardRaised, _BreakLoop, SyntaxError, ValueError, TypeError, KeyError,
            ArithmeticError, IndexError, RecursionError):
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
