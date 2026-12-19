"""Paired, synthetic arithmetic bug-repair experiment. No source execution."""
import json, random, time, statistics, hashlib, tempfile
from pathlib import Path
import behavior, repair, synthesis, workflow, development, topics
ROOT=Path(__file__).parent
# Each pair is an intentionally defective ordinary calculation and an explicit target.
FAMILIES=[
 ('a-b','a+b',2),('a+b','a*b',2),('a*3','a*2',1),('a+2','a+3',1),
 ('a>b','a>=b',2),('a<=b','a<b',2),('a*a+b','a*a-b',2),('a*b+b','a*b+a',2),
 ('(a+b)*(a+2)','(a+b)*(a+1)',2),('(a+b)*(a-b)','(a-b)*(a-b)',2),
 ('a*2 if a<0 else a+2','a*2 if a<0 else a+3',1),
 ('a+b if a<b else a-b','a+b if a<=b else a-b',2),
 ('a//b if b else 1','a//b if b else 0',2),('a%3','a%2',1),
 ('a*a if a>b else b+b','a*a if a>b else b*b',2),
 ('a+b+c','a*b+c',3),('a+b if c else a+b','a+b if c else a-b',3),
 ('a+b','a*a+b*b',2),('a*2','a*3+1',1),('a-b','(a+1)*(b+2)',2),
 ('a+b','a if a>b else b',2),('a*2','a-1 if a%2 else a+1',1),
 ('a-b','a*b if a<0 else a+b',2),('a+b','a+b if c else a-b',3)]

def cases():
    for i,(bad,good,arity) in enumerate(FAMILIES):
        params=list('abc'[:arity]);fn=f'calc_{i:02d}';prompt=f'def {fn}({", ".join(params)}):\n    return '
        _,expr=behavior.parse_function(prompt+good,fn);rng=random.Random(856215+i);seen=set();splits=[]
        for span,n in [(12,24),(150,64)]:
            rows=[]
            def add(a):
                if a in seen:return
                seen.add(a);rows.append({'args':list(a),'expected':behavior.interpret(expr,dict(zip(params,a)))})
            # Equality and mixed zeros in both sets (distinct tuples).
            for x in ([0,1,-1,2,-2] if span==12 else [31,-31,32,-32,33]):
                add((x,)*arity)
                if arity>1:
                    for j in range(arity):
                        a=[x+k for k in range(arity)];a[j]=0;add(tuple(a))
            # unary search span has 25 distinct inputs; enough for 24.
            while len(rows)<n:add(tuple(rng.randint(-span,span) for _ in params))
            splits.append({'function':fn,'cases':rows})
        yield prompt+bad+'\n',prompt,*splits

def run():
    rows=[]
    for body,prompt,fit,held in cases():
        t=time.perf_counter();x=repair.propose(body,fit,held);newtime=time.perf_counter()-t
        t=time.perf_counter();old=synthesis.synthesize(prompt,fit,held);oldtime=time.perf_counter()-t
        rows.append({'function':fit['function'],'source':body,'fit':fit,'validation':held,'proposal':x['candidate'],'status':x['status'],'method':x['method'],
                     'baseline_pass':x['before_validation']['passed'],'candidate_pass':x.get('after_validation',{}).get('passed',0),
                     'validation_total':x['before_validation']['total'],'regressions':x.get('validation_delta',{}).get('regressions'),
                     'old_manual_blank_status':old['status'],'old_manual_blank_completion':old['completion'],
                     'repair_seconds':newtime,'manual_blank_seconds':oldtime,'local_attempts':x['local_attempts'],'search_attempts':x['search_attempts']})
    return {'scope':'Targeted synthetic arithmetic bugs. Explicit independent held-out examples; no code execution. v0.20 existing synthesis requires manually blanking return. Comparison with that assisted route is separate. Not general software repair.',
            'summary':{'tasks':len(rows),'validated_proposals':sum(x['status']=='validated_proposal' for x in rows),'local_mutation':sum(x['method']=='local_mutation' for x in rows),'bounded_synthesis':sum(x['method']=='bounded_synthesis' for x in rows),'baseline_validation_pass':sum(x['baseline_pass'] for x in rows),'candidate_validation_pass':sum(x['candidate_pass'] for x in rows),'validation_cases':sum(x['validation_total'] for x in rows),'manual_blank_solved':sum(x['old_manual_blank_status']=='validation_pass' for x in rows),'repair_seconds':sum(x['repair_seconds'] for x in rows),'manual_blank_seconds':sum(x['manual_blank_seconds'] for x in rows)},'rows':rows}
def paired_timing(clock=None):
    now=time.perf_counter if clock is None else clock
    tasks=list(cases());times={'repair':[],'manual_blank':[]}
    for i in range(9):
        for method in (('repair','manual_blank') if i%2==0 else ('manual_blank','repair')):
            start=now()
            for body,prompt,fit,held in tasks:
                r=repair.propose(body,fit,held) if method=='repair' else synthesis.synthesize(prompt,fit,held)
                assert r['status']==('validated_proposal' if method=='repair' else 'validation_pass')
            times[method].append(now()-start)
    med={k:statistics.median(v) for k,v in times.items()}
    return dict(samples_seconds=times,median_seconds=med,relative_time_reduction_percent=100*(1-med['repair']/med['manual_blank']),scope='Alternating warm full 24-task runs. Manually blanked baseline excludes manual preparation. Candidate repair includes baseline checks and diff.')

if __name__=='__main__':
    r=run();rejected=0
    for body,prompt,fit,held in cases():
        try:synthesis.synthesize(body,fit,held)
        except ValueError:rejected+=1
    r['summary']['old_completed_source_rejected']=rejected
    r['timing']=paired_timing()
    (ROOT/'self-development-v21.json').write_text(json.dumps(r,indent=2));print(json.dumps(r['summary'],indent=2));print(r['timing'])
