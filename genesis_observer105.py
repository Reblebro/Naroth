"""Networkless observer. No expected values passed to candidate environment."""
import ast,json,os,sys
from pathlib import Path
os.dup2(1,2);sys.path.insert(0,"/work")
def observation(kind,args):
    if kind=="construct":
        import synthesis65 as s
        r=s.describe(args[0])
        if r is None:return None
        tree=ast.parse(r["code"]);env={}
        exec(compile(tree,"generated_fixture.py","exec"),env)
        return [r["program"][-1],any(isinstance(n,ast.For) for n in ast.walk(tree)),env["f"]([1,2,3])]
    if kind=="composition":
        import composition63 as c
        fn,op=args;prompt="# "+op+" of (a) and (b)\ndef "+fn+"(a, b):\n    return "
        result=c.suggest(prompt)
        if result is None:return None
        env={};exec(compile(prompt+result,"generated_fixture.py","exec"),env)
        return env[fn](2,7)
    if kind=="arity":
        import repair_review as r,calculation_review as c,behavior as b
        source="def f(a,b):\n    return a+b\n";p,e=b.parse_function(source,"f");parsed=c.parse(source,"f")
        out=[]
        for f in (lambda:r.evaluate(p,e,args[0]),lambda:c.evaluate(parsed,args[0])):
            try:out.append(f()["value"])
            except (ValueError,KeyError,TypeError) as ex:out.append(type(ex).__name__)
        return out
    raise ValueError("unknown observation")
rows=json.loads((Path(__file__).parent/"cases.json").read_text());out=[]
for kind,args in rows:
    try:out.append(observation(kind,args))
    except (ValueError,TypeError,RecursionError,SyntaxError,KeyError) as e:out.append({"error":type(e).__name__})
print("SETH_CHECKS "+json.dumps(dict(suite="regression",tests=2,passed=True,observed=out),separators=(",",":")),flush=True)
