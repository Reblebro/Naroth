"""Paired bounded synthesis benchmark: same examples, no validation-guided choice."""
import argparse, importlib.util, json, random, sys, time
from pathlib import Path
import behavior, synthesis, synthesis_benchmark
ROOT=Path(__file__).parent

def load_old(path):
    spec=importlib.util.spec_from_file_location('synthesis_baseline',path)
    mod=importlib.util.module_from_spec(spec);sys.modules[spec.name]=mod;spec.loader.exec_module(mod);return mod

def extended_tasks():
    families=[('a+1 if a>b else b-1',2),('a+b if a>b else a-b',2),('a*2 if a<0 else a+3',1),('a*b if a<0 else a+b',2),('a-1 if a%2 else a+1',1),('a if a>b else b+1',2),('a*a if a>b else b*b',2),('a*b if a>b else 0',2),('a+1 if a else b+1',2),('a+1 if a==b else a-1',2),('(a+b)*(a-b)',2),('(a+1)*(b+2)',2),('(a-b)*(b+1)',2),('(a+2)*(b+3)',2),('a*b+c',3),('a+b if c else a-b',3)]
    for i,(expr,arity) in enumerate(families):
        args=list('abc'[:arity]);fn=f'piece_{i:02}';prompt=f'def {fn}({", ".join(args)}):\n    return '
        _,oracle=behavior.parse_function(prompt+expr,fn);rng=random.Random(71027+i);seen=set();fit=[];audit=[]
        def insert(a,group):
            if a not in seen:
                seen.add(a);group.append({'args':list(a),'expected':behavior.interpret(oracle,dict(zip(args,a)))})
        for x in (0,1,-1,2,-2):insert((x,)*arity,fit)
        # Explicit mixed-zero and equality-boundary cases in both splits.
        for i0 in range(arity):
            for x in (3,-3):
                a=[x+j for j in range(arity)];a[i0]=0;insert(tuple(a),fit)
            for x in (41,-41):
                a=[x+7*j for j in range(arity)];a[i0]=0;insert(tuple(a),audit)
        for group,count,span in [(fit,30,20),(audit,64,160)]:
            while len(group)<count:insert(tuple(rng.randint(-span,span) for _ in args),group)
        yield prompt,{'function':fn,'cases':fit},{'function':fn,'cases':audit}

def main():
    p=argparse.ArgumentParser();p.add_argument('baseline',type=Path);a=p.parse_args();old=load_old(a.baseline);rows=[]
    sets=[('prior40',list(synthesis_benchmark.tasks())),('extended16',list(extended_tasks()))]
    for suite,tasks in sets:
        for prompt,fit,audit in tasks:
            row={'suite':suite,'function':fit['function']}
            for key,solver in [('old',old),('new',synthesis)]:
                start=time.perf_counter();r=solver.synthesize(prompt,fit,audit);elapsed=time.perf_counter()-start
                row[key]={'seconds':elapsed,'status':r['status'],'completion':r['completion'],'cost':r.get('cost'),'stop':r['stop'],'attempted':r['attempted'],'branch_probes':r['branch_probes'],'directed_probes':r['directed_probes'],'branch_cache_hits':r.get('branch_cache_hits',0)}
            rows.append(row);print(row['function'],row['old']['status'],row['new']['status'],row['new']['completion'],flush=True)
    summary={}
    for suite,_ in sets:
        items=[r for r in rows if r['suite']==suite];summary[suite]={k:{'solved':sum(r[k]['status']=='validation_pass' for r in items),'total':len(items),'seconds':sum(r[k]['seconds'] for r in items),'attempts':sum(r[k]['attempted'] for r in items),'branch_probes':sum(r[k]['branch_probes'] for r in items),'directed_probes':sum(r[k]['directed_probes'] for r in items)} for k in ('old','new')}
    report={'scope':'Synthetic pure integer expressions within a bounded grammar. Same fit/independent audit inputs for both. Extended families target new capabilities; not independent general intelligence. Single paired run, not laptop performance.','summary':summary,'rows':rows};(ROOT/'comparison-v17.json').write_text(json.dumps(report,indent=2));print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
