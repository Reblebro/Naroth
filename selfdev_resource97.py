"""Generated trusted Linux meminfo contract and bounded AST guard proposals.
Unknown/missing units are not trustworthy measurements. No injected faults.
"""
import ast,random
def meminfo_cases():
    def row(text,expected):return ("hardware","memory_values",[text],expected)
    def valid(name,n,sep=" "):return f"{name}:{sep}{n}{sep}kB"
    rng=random.Random(9704);public=[];hidden=[]
    for n in (0,1,17,4096):
        public.extend((row(valid("MemAvailable",n),{"MemAvailable":n*1024}),
            row(f"MemTotal: {n} MB",{}),row(f"MemAvailable: {n}",{})))
    for _ in range(8):
        n=rng.randrange(2,2**22);m=rng.randrange(2,2**20)
        hidden.extend((row(valid("MemTotal",n,"\t")+f"\nMemAvailable: {m} bytes",{"MemTotal":n*1024}),
            row(f"MemTotal: {n} KB\n"+valid("MemAvailable",m),{"MemAvailable":m*1024})))
    hidden.extend((row("MemTotal: 9 kB extra",{}),row("MemAvailable: -1 kB",{}),row("MemFree: 9 kB",{}),
        row("MemTotal: 10 kB\nMemAvailable: 2 kB",{"MemTotal":10240,"MemAvailable":2048})))
    return tuple(public),tuple(hidden)
def guard_mutations(source,probe,rewrite):
    """Infer possible length/unit guards from public examples and source AST."""
    units={row[2][0].split()[-1] for row in probe.public if row[-1] and len(row[2][0].split())==3}
    if len(units)!=1:return
    unit=next(iter(units))
    for f in ast.parse(source).body:
        if not isinstance(f,ast.FunctionDef) or f.name!=probe.symbol:continue
        for node in ast.walk(f):
            if not isinstance(node,ast.Compare) or len(node.ops)!=1 or not isinstance(node.ops[0],ast.GtE) or len(node.comparators)!=1:continue
            if not isinstance(node.left,ast.Call) or not isinstance(node.left.func,ast.Name) or node.left.func.id!="len" or len(node.left.args)!=1 or not isinstance(node.left.args[0],ast.Name):continue
            n=node.comparators[0]
            if not isinstance(n,ast.Constant) or type(n.value) is not int or n.value!=2:continue
            name=node.left.args[0].id
            for relation in (">=","=="):
                for guard in ("",f" and {name}[2] == {unit!r}"):
                    yield "unit-guard:"+relation+(":"+unit if guard else ""),rewrite(source,node,f"(len({name}) {relation} 3{guard})")
