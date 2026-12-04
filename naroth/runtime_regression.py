"""Compare both inference paths across existing coding benchmark prompts."""
import json, time
from pathlib import Path
import torch, native, benchmark, retrieval_curriculum, retrieval_benchmark

def main():
    torch.set_num_threads(2);m,c=native.load(Path(__file__).parent/'seed'/'best.pt');rows=[]
    cases=[('plain',p,e,80) for p,e in benchmark.CASES]
    for item in retrieval_curriculum.build(48,62397,'check_'):
        ref,header,last=item['text'].splitlines();cases.append(('retrieved',ref+'\n'+header+'\n    return ',last.removeprefix('    return '),48))
    for group,p,e,n in cases:
        entry=dict(group=group,prompt=p,expected=e)
        for backend in ('baseline','cached'):
            m.decode_backend=backend;start=time.perf_counter();result=m.generate(p,n);elapsed=time.perf_counter()-start;line=result.strip().splitlines();entry[backend]=dict(raw=result,match=retrieval_benchmark.score(line[0] if line else '',e),seconds=elapsed)
        entry['identical']=entry['baseline']['raw']==entry['cached']['raw'];rows.append(entry)
    summary={g:{'total':sum(r['group']==g for r in rows),'identical':sum(r['group']==g and r['identical'] for r in rows),**{b:{'correct':sum(r['group']==g and r[b]['match'] for r in rows),'total_seconds':sum(r[b]['seconds'] for r in rows if r['group']==g)} for b in ('baseline','cached')}} for g in ('plain','retrieved')}
    report=dict(step=c['step'],threads=2,summary=summary,cases=rows,scope='Previously used elementary coding benchmark; no generated code executed. Single pass timings are illustrative.')
    Path('runtime-regression-v06.json').write_text(json.dumps(report,indent=2));print(json.dumps(summary,indent=2))
    if not all(r['identical'] for r in rows):raise SystemExit('Output discrepancy')
if __name__=='__main__':main()
