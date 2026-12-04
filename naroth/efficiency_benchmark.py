"""Repeatable local measurements, no project code executed."""
import json,time,statistics,random,tempfile,sqlite3
from pathlib import Path
import torch,native,balanced,grounded,focus,waypoints

def measure(fn,n=9):
    times=[]
    for i in range(n):
        t=time.perf_counter();fn();times.append(time.perf_counter()-t)
    return statistics.median(times)

def run():
    torch.set_num_threads(2);m,_=native.load(Path(__file__).parent/'seed/best.pt')
    x,y=focus.batch(balanced.masked_records(Path(__file__).parent/'retrieval-train.jsonl'),random.Random(222),24,192)
    def step(fn):
        m.zero_grad(set_to_none=True);fn(m,x,y).backward()
    # Compare alternating measurements of identical tensors and gradients; no optimizer updates.
    for _ in range(3):step(native.loss);step(balanced.selective_loss)
    a=[];b=[]
    for _ in range(30):
        for fn,times in [(native.loss,a),(balanced.selective_loss,b)]:
            t=time.perf_counter();step(fn);times.append(time.perf_counter()-t)
    prompt='def add(x,y):\n    return '
    rows=[(f'{i}.py',i,'\n'.join(f'def f_{i}_{j}(a,b): return a+b' for j in range(80))+'\n'+('def add(a,b): return a+b' if i==4 else '')) for i in range(48)]
    def query():return grounded.choose_reference(rows,prompt)
    grounded.reference_catalog.cache_clear();expected=query();cold=measure(lambda:(grounded.reference_catalog.cache_clear(),query()));warm=measure(query)
    assert query()==expected
    return dict(training_full_ms=statistics.median(a)*1000,training_selective_ms=statistics.median(b)*1000,training_scored_positions=int((y!=-100).sum()),training_all_positions=y.numel(),reference_cold_ms=cold*1000,reference_warm_ms=warm*1000,reference_fixture_files=len(rows),reference_cache=grounded.reference_catalog.cache_info()._asdict(),scope='Synthetic 48-file Python retrieval fixture; repeated within one process. Training forward/backward only, 30 paired repeats, same fixed batch. No measured watts.')
if __name__=='__main__':print(json.dumps(run(),indent=2))
