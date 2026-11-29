"""Compare candidate checkpoints on existing coding tasks and fresh reference identifiers."""
import argparse,json,time
from pathlib import Path
import torch,native,benchmark,retrieval_curriculum,retrieval_benchmark

def cases(seed=62397,count=48):
    return [(ref+'\n'+header+'\n    return ',last.removeprefix('    return ')) for ref,header,last in (r['text'].splitlines() for r in retrieval_curriculum.build(count,seed,'check_' if seed==62397 else 'fresh_'))]
def evaluate(path,groups):
    m,c=native.load(path);m.decode_backend='cached';result={}
    for group,items in groups.items():
        start=time.perf_counter();out=[]
        for p,e in items:
            lines=m.generate(p,48 if group!='plain' else 80).strip().splitlines();g=lines[0] if lines else ''
            out.append(dict(prompt=p,expected=e,actual=g,match=retrieval_benchmark.score(g,e)))
        result[group]=dict(correct=sum(r['match'] for r in out),total=len(out),seconds=time.perf_counter()-start,cases=out)
    return dict(model=str(path),step=c['step'],groups=result)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('paths',nargs='+',type=Path);p.add_argument('--fresh',action='store_true');p.add_argument('--output',type=Path);a=p.parse_args();torch.set_num_threads(2)
    groups={'plain':benchmark.CASES,'reference':cases()} if not a.fresh else {'fresh_reference':cases(20261128,128)}
    r=[evaluate(path,groups) for path in a.paths];a.output and a.output.write_text(json.dumps(r,indent=2));print([(x['step'],{g:r['correct'] for g,r in x['groups'].items()}) for x in r])
