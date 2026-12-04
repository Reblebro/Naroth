"""Fixed, deterministic example-driven benchmark, no reference implementation in prompts.
Oracle expressions are used only to produce search and disjoint audit examples.
"""
import random, json, time, statistics
from pathlib import Path
import behavior, synthesis
ROOT=Path(__file__).parent
# Twenty small pure-function families, two independently named tasks each.
FAMILIES=[('sum_values','x+y',2),('difference','x-y',2),('product','x*y',2),('increment','x+1',1),('double','x*2',1),('square','x*x',1),('absolute','-x if x<0 else x',1),('smaller','x if x<y else y',2),('larger','x if x>y else y',2),('is_even','x%2==0',1),('is_positive','x>0',1),('is_equal','x==y',2),('double_sum','2*(x+y)',2),('sum_squares','x*x+y*y',2),('offset_product','x*y+1',2),('squared_difference','(x-y)*(x-y)',2),('clamp_low','x if x>0 else 0',1),('mod_three','x%3',1),('safe_divide','x//y if y else 0',2),('sum_three','x+y+z',3)]

def tasks():
    for k,(name,expr,arity) in enumerate(FAMILIES):
        for rep in range(2):
            rng=random.Random(86417+k*37+rep);args=list('xyz'[:arity]); fn=f'{name}_{rep}'
            # Use original evaluator as oracle, not eval/exec. Audit values never appear in fit examples.
            _,e=behavior.parse_function(f'def {fn}({",".join(args)}): return {expr}',fn)
            values=set();train=[];audit=[]
            while len(train)<24 or len(audit)<48:
                group=train if len(train)<24 else audit
                limit=12 if group is train else 80
                a=tuple(rng.randint(-limit,limit) for _ in args)
                if a in values:continue
                values.add(a);group.append({'args':list(a),'expected':behavior.interpret(e,dict(zip(args,a)))})
            # Add explicit zero & ties to fit set if not already present, while retaining disjointness.
            for a in [tuple(0 for _ in args),tuple(1 for _ in args),tuple(-1 for _ in args),tuple(3 if i==0 else 0 for i in range(arity))]:
                if a not in values:
                    train.append({'args':list(a),'expected':behavior.interpret(e,dict(zip(args,a)))});values.add(a)
            yield f'def {fn}({", ".join(args)}):\n    return ',{'function':fn,'cases':train},{'function':fn,'cases':audit}

def main():
    import torch, adaptive
    torch.set_num_threads(2)
    old=adaptive.Adaptive(ROOT/'seed/best.pt',ROOT/'seed/composition-best.pt')
    rows=[]
    for prompt,fit,audit in tasks():
        # v0.15 neural model can see a compact prefix of fit cases or no prefix.
        # No reference exists; its reference transfer path cannot produce a candidate.
        # Choose baseline candidate by training performance only.
        prefix='# examples: '+ '; '.join(str(c['args'])+' -> '+str(c['expected']) for c in fit['cases'][:3])+'\n'
        candidates=[];start=time.perf_counter()
        for p in (prompt,prefix+prompt):
            r=old.complete(p,48);s=r.get('completion') or ''
            f=behavior.evaluate(prompt+s+'\n',fit);candidates.append((f['passed'],s,f['status']))
        a=max(candidates,key=lambda c:c[0]);baseline=behavior.evaluate(prompt+a[1]+'\n',audit);old_time=time.perf_counter()-start
        start=time.perf_counter();new=synthesis.synthesize(prompt,fit,audit);new_time=time.perf_counter()-start
        old_ok=a[2]=='pass' and baseline['status']=='pass';new_ok=new['status']=='validation_pass'
        rows.append(dict(function=fit['function'],old_completion=a[1],old_training_passed=a[0],old_audit=baseline,old_solved=old_ok,old_seconds=old_time,new=new,new_solved=new_ok,new_seconds=new_time))
        print(f'{fit["function"]}: old={old_ok} new={new_ok} {new["completion"]} ({new_time:.3f}s)',flush=True)
    report=dict(scope='40 synthetic integer/boolean functions; grammar families intentionally in scope; 24+ fit cases and 48 disjoint audit inputs per problem; audit not used to choose output. Baseline neural gets plain prompt and 3 fit examples, selected by fit score; new method gets full fit suite. This is a workflow capability comparison, not equal-context neural reasoning.',total=len(rows),old_solved=sum(r['old_solved'] for r in rows),new_solved=sum(r['new_solved'] for r in rows),old_total_seconds=sum(r['old_seconds'] for r in rows),new_total_seconds=sum(r['new_seconds'] for r in rows),rows=rows)
    (ROOT/'synthesis-v16.json').write_text(json.dumps(report,indent=2));print({k:v for k,v in report.items() if k!='rows'})
if __name__=='__main__':main()
