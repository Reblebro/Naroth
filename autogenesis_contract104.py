"""Frozen natural-source observations. Public behavior and hidden cases are separate.
The native generator receives only the public contract and exact editable span.
No expected patch enters native inference. Deterministic controls are separate.
"""
import ast,random,re
from dataclasses import dataclass
@dataclass(frozen=True)
class Contract:
    id:str
    path:str
    symbol:str
    span:str
    description:str
    prompt:str
    names:tuple
    calls:tuple
    priority:int
    public:tuple
    hidden:tuple
def rev(a,b):return ["project_review","assess",["scale-build","ok",{"reported_exit_code":0,"head":a},b]]
def frame(s):return ["crash_frames","frame",["#00 pc 00001234 libfoo.so "+s]]
def cpu(n,q):return ["hardware","limit_cpu",[n,q]]
def valid_revision(s):return type(s) is str and re.fullmatch("[0-9a-f]{40}|[0-9a-f]{64}",s) is not None
def expected_revision(a,b):
    return "agree" if valid_revision(a) and valid_revision(b) and a==b else "differ" if valid_revision(a) and valid_revision(b) else "unknown"
def revrow(a,b):return [*rev(a,b),expected_revision(a,b)]
def framerow(s,good,build=None):return [*frame(s),dict(index=0,relative_pc="0x1234",module="libfoo.so",build_id=build) if good else None]
def cpurow(n,q):
    try:
        a,b=q.split();a=int(a);b=int(b)
        value=max(1,min(n,(a+b-1)//b)) if a>0 and b>0 else max(1,n)
    except (ValueError,AttributeError):value=max(1,n)
    return [*cpu(n,q),value]
rng=random.Random(104031)
rev_hidden=[]
for n in (40,64):
    a="".join(rng.choice("0123456789abcdef") for _ in range(n))
    b=("1" if a[0]=="0" else "0")+a[1:]
    for x,y in ((a,a),(a,b),(a[:-1],a[:-1]),(a,a.upper()),("?"*n,"?"*n"),(None,a),(a,None),(a,"bad")):rev_hidden.append(revrow(x,y))
frame_hidden=[]
for i in range(10):
    s="".join(rng.choice("0123456789ABCDEF") for _ in range(8+i))
    frame_hidden.extend([framerow("(BuildId: "+s+")",True,s.lower()),framerow("(BuildId: "+s+") (BuildId: invalid)",False),framerow("(BuildId: xyz) (BuildId: "+s+")",False),framerow("(BuildId: "+s+") (BuildId: "+s+")",False)])
cpu_hidden=[]
for i in range(12):
    n=rng.randint(2,24);p=rng.randint(100,10000);q=rng.randint(1,3*p)
    for x in (f"{q} {p}",f"-{q} {p}",f"{q} -{p}",f"{q} 0"):cpu_hidden.append(cpurow(n,x))
CONTRACTS=(
 Contract("revision-validity","project_review.py","assess","isinstance(head, str) and isinstance(scale_head, str)",
 "Malformed revision identifiers are reported as matching or different instead of unknown. Both inputs must be valid lowercase 40/64 hex hashes.",
 "Python predicate: head and scale_head are lowercase hex Git IDs of length 40 or 64. Return boolean expression:",
 ("head","scale_head","re","isinstance","str","bool","len"),("re.fullmatch","isinstance","bool","len"),90,
 tuple(revrow(a,b) for a,b in (("bad","bad"),("bad","other"),("a"*40,"a"*40),("a"*40,"b"*40),(None,"a"*40))),tuple(rev_hidden)),
 Contract("frame-buildid-integrity","crash_frames.py","frame","len(builds) > 1 or ('BuildId:' in suffix and (not builds))",
 "A frame containing both a valid BuildId and a malformed BuildId is accepted. Reject any duplicate or malformed BuildId marker.",
 "Python reject condition: builds is list of valid IDs; suffix is text. Reject multiple BuildId: markers or unmatched markers. Expr:",
 ("builds","suffix","len"),("len","suffix.count"),80,
 (framerow("(BuildId: abcd1234) (BuildId: xyz)",False),framerow("(BuildId: abcd1234)",True,"abcd1234"),framerow("(BuildId: xyz)",False),framerow("",True)),tuple(frame_hidden)),
 Contract("cpu-quota-validity","hardware.py","limit_cpu","max(1, min(affinity, math.ceil(int(q) / int(p)))) if q != 'max' else affinity",
 "A negative numeric CPU quota or period is treated as a real constraint rather than invalid input. Fall back to positive affinity for invalid quotas.",
 "Python expression: q,p numeric strings or q='max'. Positive quota and period: ceil(q/p) clamped 1..affinity; otherwise max(1,affinity):",
 ("q","p","affinity","math","int","max","min"),("int","max","min","math.ceil"),70,
 tuple(cpurow(n,q) for n,q in ((8,"-1 100000"),(8,"100000 -1"),(8,"150000 100000"),(8,"max 100000"),(8,"bad"))),tuple(cpu_hidden)),
)
BY_ID={x.id:x for x in CONTRACTS}
def baseline_expr(ident):
    # Explicit human-authored comparator, NEVER presented as native output.
    return {
      "revision-validity":"bool(isinstance(head, str) and isinstance(scale_head, str) and re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}', head) and re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}', scale_head))",
      "frame-buildid-integrity":"len(builds) > 1 or suffix.count('BuildId:') != len(builds)",
      "cpu-quota-validity":"max(1, min(affinity, math.ceil(int(q) / int(p)))) if q != 'max' and int(q) > 0 and int(p) > 0 else max(1, affinity)"
    }[ident]
def sites(source,c):
    expected=ast.parse(c.span,mode="eval").body
    key=ast.dump(expected,include_attributes=False)
    # Exact shared preimage: revision predicate occurs in two assignments.
    tree=ast.parse(source)
    hits=[n for f in tree.body if isinstance(f,ast.FunctionDef) and f.name==c.symbol for n in ast.walk(f) if isinstance(n,ast.expr) and ast.dump(n,include_attributes=False)==key]
    # Flattened BoolOp makes common prefix part of larger expression, handled
    # as a mechanical shared prefix rather than guessing missing code.
    if c.id=="revision-validity":
        hits=[n for f in tree.body if isinstance(f,ast.FunctionDef) and f.name==c.symbol for n in ast.walk(f) if isinstance(n,ast.BoolOp) and isinstance(n.op,ast.And) and len(n.values)==3 and ast.dump(ast.BoolOp(op=ast.And(),values=n.values[:2]),include_attributes=False)==key]
        if len(hits)!=2:raise ValueError("revision preimage drift")
    elif len(hits)!=1:raise ValueError("preimage drift")
    return hits
