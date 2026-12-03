"""Compare the old neural route and explicit reference adaptation on identical tasks.
The reference includes the desired expression structure; this is NOT autonomous reasoning.
"""
import argparse,json,statistics,time,hashlib
from pathlib import Path
import torch,adaptive,intelligence,reference_transfer as transfer,retrieval_benchmark as metric
ROOT=Path(__file__).parent

def fresh():
    patterns=[('({a} - {b}) * ({a} + {b})',2),('len({a}[1:])',1),('{a}.lower().strip()',1),('{a}[1:-1]',1),('({a}, {b}, {a} + {b})',2),('{a} if {a} == {b} else {a} * {b}',2),('not ({a} < {b})',2),('round({a} / {b}, 2)',2)]
    rows=[]
    for i in range(64):
        e,n=patterns[i%len(patterns)];old=['src'+str(i),'rhs'+str(i)][:n];dst=['dst'+str(i),'arg'+str(i)][:n];f='edge_'+str(i)
        fmt=lambda a:e.format(a=a[0],b=a[-1]);rows.append((f'def {f}({", ".join(old)}): return {fmt(old)}\ndef {f}({", ".join(dst)}):\n    return ',fmt(dst)))
    return rows

def run():
    torch.set_num_threads(2);agent=adaptive.Adaptive(ROOT/'seed/best.pt',ROOT/'seed/composition-best.pt');agent.model('general');agent.model('composition')
    sets=intelligence.groups(True);sets['new_structures']=fresh();report={};paired=[]
    for group,rows in sets.items():
        results=[]
        for prompt,expected in rows:
            old=agent.complete(prompt,48);new=old if group=='plain' else transfer.resolve_pair(prompt,48)
            if group!='plain' and group!='new_structures':paired.append(prompt)
            results.append(dict(prompt=prompt,expected=expected,old=old.get('completion'),new=new.get('completion'),old_status=old['status'],new_status=new['status'],old_match=metric.score(old.get('completion'),expected),new_match=metric.score(new.get('completion'),expected)))
        report[group]=dict(total=len(rows),old=sum(x['old_match'] for x in results),new=sum(x['new_match'] for x in results),cases=results)
    timing={'neural':[],'static':[]}
    for _ in range(5):
        for name,fn in [('neural',agent.complete),('static',transfer.resolve_pair)]:
            start=time.perf_counter()
            for p in paired:fn(p,48)
            timing[name].append(time.perf_counter()-start)
    return dict(groups=report,timing=dict(requests=len(paired),samples_seconds=timing,median_seconds={k:statistics.median(v) for k,v in timing.items()},scope='Warm sequential requests, no model loading or topic database lookup; explicit reference reuse vs neural prediction'),model_hashes={k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in agent.paths.items()})
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=ROOT/'refinement-v15.json');a=p.parse_args();r=run();a.output.write_text(json.dumps(r,indent=2));print({k:{x:y for x,y in v.items() if x!='cases'} for k,v in r['groups'].items()});print(r['timing'])
