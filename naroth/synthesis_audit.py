"""Additional fixed audit, written after the search engine was frozen.
No reference text is given to synthesis; only fit examples. No tuning follows.
"""
import json, random, time
from pathlib import Path
import behavior, synthesis
ROOT=Path(__file__).parent
FAMILIES=[('3*a-b',2),('a%2==b%2',2),('a*(b+1)',2),('(a+b)*(a+b)',2),('a*a+3',1),('a if a<3 else 3',1),('a//b if b!=0 else 1',2),('a-b+c',3),('a*a-b*b',2),('a%3==1',1),('a if a>b else b+1',2),('a*3+b*2',2)]
def main():
    rows=[]
    for i,(expr,arity) in enumerate(FAMILIES):
        fn=f'audit_{i:02}';args=list('abc'[:arity]);prompt=f'def {fn}({", ".join(args)}):\n    return '
        _,oracle=behavior.parse_function(prompt+expr,fn);rng=random.Random(100011+i);seen=set();train=[];test=[]
        for a in [(0,)*arity,(1,)*arity,(-1,)*arity]:
            seen.add(a);train.append({'args':list(a),'expected':behavior.interpret(oracle,dict(zip(args,a)))})
        for group,count,span in [(train,28,20),(test,64,150)]:
            while len(group)<count:
                a=tuple(rng.randint(-span,span) for _ in args)
                if a in seen:continue
                seen.add(a);group.append({'args':list(a),'expected':behavior.interpret(oracle,dict(zip(args,a)))})
        fit={'function':fn,'cases':train};audit={'function':fn,'cases':test};r=synthesis.synthesize(prompt,fit,audit);rows.append({'function':fn,'oracle':expr,'result':r});print(fn,r['status'],r['completion'],flush=True)
    report={'solved':sum(r['result']['status']=='validation_pass' for r in rows),'total':len(rows),'scope':'12 additional synthetic functions using the same bounded grammar; 28 fit and 64 disjoint audit cases each, no search-engine edits after results. Not broad coding intelligence.','rows':rows};(ROOT/'synthesis-audit-v16.json').write_text(json.dumps(report,indent=2));print(report['solved'],report['total'])
if __name__=='__main__':main()
