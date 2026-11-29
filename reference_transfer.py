"""Explicit bounded reference adaptation. Transforms syntax, never runs code."""
import ast
VERSION='reference-transfer-v1'
MAX_BYTES=8192
BUILTINS=frozenset(('len','sum','min','max','abs','bool','sorted','round','int','str','float'))
METHODS=frozenset(('strip','lstrip','rstrip','lower','upper','casefold','swapcase','split','isdigit','isalpha','isalnum','startswith','endswith','replace','count'))
OPERATORS=(ast.Add,ast.Sub,ast.Mult,ast.Div,ast.FloorDiv,ast.Mod,ast.Pow,ast.UAdd,ast.USub,ast.Not,ast.Invert,ast.And,ast.Or,ast.Eq,ast.NotEq,ast.Lt,ast.LtE,ast.Gt,ast.GtE,ast.Is,ast.IsNot,ast.In,ast.NotIn)
class Unsupported(ValueError): pass

def function(text):
    if not isinstance(text,str) or len(text.encode())>MAX_BYTES or '\x00' in text:raise Unsupported('Source exceeds supported text limits')
    tree=ast.parse(text)
    if sum(1 for _ in ast.walk(tree))>256:raise Unsupported('Source exceeds AST limit')
    if len(tree.body)!=1 or type(tree.body[0]) is not ast.FunctionDef:raise Unsupported('Expected one standalone function')
    f=tree.body[0];a=f.args
    if f.decorator_list or f.returns or getattr(f,'type_params',[]) or a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or a.defaults or any(p.annotation for p in a.args) or len(a.args)>16 or len(f.body)!=1 or type(f.body[0]) is not ast.Return or f.body[0].value is None:raise Unsupported('Expected simple positional function with a single return expression')
    names=[p.arg for p in a.args]
    if len(names)!=len(set(names)):raise Unsupported('Duplicate parameters')
    return f,names

def target_function(prompt):
    if not isinstance(prompt,str) or not prompt.endswith('return '):raise Unsupported('Expected unfinished return followed by a space')
    f,names=function(prompt+'None\n');v=f.body[0].value
    if type(v) is not ast.Constant or v.value is not None or ast.get_source_segment(prompt+'None\n',v)!='None' or v.end_lineno!=len((prompt+'None').splitlines()) or v.end_col_offset!=len((prompt+'None').splitlines()[-1].encode()):raise Unsupported('Return is not an empty terminal placeholder')
    return f,names

def transfer(prompt,reference):
    try:
        target,dst=target_function(prompt);src,old=function(reference)
        if src.name!=target.name or len(old)!=len(dst):raise Unsupported('Reference function name or arity differs')
        mapping=dict(zip(old,dst));expr=src.body[0].value
        def visit(n):
            t=type(n)
            if t is ast.Name:
                if n.id not in mapping:raise Unsupported('Unresolved external name: '+n.id)
                return ast.Name(id=mapping[n.id],ctx=ast.Load())
            if t is ast.Constant:
                if type(n.value) not in (int,float,bool,str,type(None)):raise Unsupported('Unsupported literal')
                return n
            if t is ast.Call:
                if n.keywords or len(n.args)>16:raise Unsupported('Keyword or oversized call')
                if type(n.func) is ast.Name:
                    name=n.func.id
                    if name not in BUILTINS or name in mapping or name in dst or name==src.name:raise Unsupported('Unresolved or shadowed function: '+name)
                    func=ast.Name(id=name,ctx=ast.Load())
                elif type(n.func) is ast.Attribute and n.func.attr in METHODS:func=ast.Attribute(value=visit(n.func.value),attr=n.func.attr,ctx=ast.Load())
                else:raise Unsupported('Unsupported call target')
                return ast.Call(func=func,args=[visit(x) for x in n.args],keywords=[])
            if t in OPERATORS:return n
            if t in (ast.BinOp,ast.UnaryOp,ast.BoolOp,ast.Compare,ast.IfExp,ast.Subscript,ast.Slice,ast.Tuple,ast.List):
                for field,val in ast.iter_fields(n):
                    if isinstance(val,ast.expr_context):continue
                    if isinstance(val,ast.AST):setattr(n,field,visit(val))
                    elif isinstance(val,list):setattr(n,field,[visit(x) for x in val])
                return n
            raise Unsupported('Unsupported expression: '+t.__name__)
        result=ast.unparse(ast.fix_missing_locations(visit(expr)))
        if len(result.encode())>MAX_BYTES:raise Unsupported('Adapted expression exceeds text limit')
        compile(prompt+result+'\n','<reference-transfer>','exec',dont_inherit=True)
        return result,None
    except (SyntaxError,ValueError,RecursionError,TypeError,UnicodeError) as exc:return None,str(exc)

def split_pair(prompt):
    if not isinstance(prompt,str) or len(prompt.encode())>MAX_BYTES*2:return None
    lines=prompt.splitlines(keepends=True)
    if len(lines)<2 or not lines[0].startswith('def ') or not lines[1].startswith('def '):return None
    return ''.join(lines[1:]),lines[0].rstrip('\r\n')

def resolve_pair(prompt,tokens=48):
    if type(tokens)!=int or not 1<=tokens<=80:raise ValueError('tokens must be 1–80')
    pair=split_pair(prompt)
    if pair is None:return dict(status='no_reference',completion=None,verified=False,reason='Expected reference followed by unfinished function')
    target,ref=pair
    return resolve_reference(target,ref,tokens)

def resolve_reference(target,ref,tokens=48):
    if type(tokens)!=int or not 1<=tokens<=80:raise ValueError('tokens must be 1–80')
    completion,reason=transfer(target,ref)
    common=dict(engine=VERSION,method='static parameter substitution',verified=False,reference=ref)
    if completion is None:return dict(common,status='unsupported_reference',completion=None,reason=reason)
    if len(completion.encode())>tokens:return dict(common,status='output_limit',completion=None,required_bytes=len(completion.encode()))
    return dict(common,status='reference_adapted',completion=completion,syntax_valid=True,structural_match=True,scope='Reference structure only; behavior and intended semantics unverified. No code executed.')

def resolve_topic(db,name,prompt,path=None,tokens=48):
    import topic_ground
    if type(tokens)!=int or not 1<=tokens<=80:raise ValueError('tokens must be 1–80')
    target_function(prompt)
    ref,reason=topic_ground.select_topic_reference(db,name,prompt,path)
    if ref is None:return dict(status='no_reference',reason=reason,topic=name,completion=None,verified=False)
    return dict(resolve_reference(prompt,ref['reference'],tokens),topic=name,evidence=ref,source_policy='Current indexed topic sources only; refresh first.')
