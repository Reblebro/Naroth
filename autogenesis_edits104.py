"""Mechanical typed edit decoder. The expression is generated, not synthesized.
Scope is a specific AST preimage and explicitly authorized names/calls only.
"""
import ast,difflib
import autogenesis_contract104 as policy
import self_evolve97 as e
ALLOWED=(ast.Expression,ast.BoolOp,ast.And,ast.Or,ast.UnaryOp,ast.Not,ast.USub,ast.Compare,ast.Eq,ast.NotEq,ast.Lt,ast.LtE,ast.Gt,ast.GtE,ast.Is,ast.IsNot,ast.In,ast.NotIn,ast.IfExp,ast.Call,ast.Name,ast.Load,ast.Constant,ast.Attribute,ast.BinOp,ast.Add,ast.Sub,ast.Mult,ast.Div,ast.FloorDiv,ast.Mod)
def decode(source,c,raw,typed=False):
    if typed:
        if not raw.startswith("E:"):raise ValueError("missing typed edit prefix")
        raw=raw[2:]
    expr=raw.strip()
    if not 0<len(expr)<=320:raise ValueError("expression size")
    root=ast.parse(expr,mode="eval")
    nodes=list(ast.walk(root))
    if len(nodes)>96:raise ValueError("AST size")
    for n in nodes:
        if type(n) not in ALLOWED:raise ValueError("syntax not allowed")
        if isinstance(n,ast.Name) and n.id not in c.names:raise ValueError("name outside scope")
        if isinstance(n,ast.Constant) and (type(n.value) not in (int,str,bool,type(None)) or len(str(n.value))>100):raise ValueError("constant bound")
        if isinstance(n,ast.Attribute) and ast.unparse(n) not in c.calls:raise ValueError("attribute outside scope")
        if isinstance(n,ast.Call) and (ast.unparse(n.func) not in c.calls or n.keywords or len(n.args)>3):raise ValueError("call outside scope")
    hits=policy.sites(source,c);out=source
    for n in sorted(hits,key=lambda n:(n.lineno,n.col_offset),reverse=True):
        replacement=expr
        if c.id=="revision-validity":
            replacement="("+expr+") and ("+ast.unparse(n.values[-1])+")"
        out=e.rewrite(out,n,"("+replacement+")")
    if out==source:raise ValueError("unchanged")
    patch="".join(difflib.unified_diff(source.splitlines(True),out.splitlines(True),fromfile="a/"+c.path,tofile="b/"+c.path))
    if not 0<len(patch.encode())<=8192:raise ValueError("patch size")
    return out,patch
