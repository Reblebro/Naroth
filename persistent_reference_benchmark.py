import sys, tempfile,time,statistics,json,contextlib
from pathlib import Path
sys.path.insert(0,sys.argv[1]);import grounded,waypoints
with tempfile.TemporaryDirectory() as d:
    root=Path(d)/'project';root.mkdir();db=Path(d)/'db';prompt='def add(x,y):\n    return '
    for i in range(48):
        (root/f'{i:02}.py').write_text('\n'.join(f'def f_{i}_{j}(a,b): return a+b' for j in range(80))+'\n'+('def add(a,b): return a+b' if i==4 else ''))
    waypoints.index(db,root);start=time.perf_counter();expected=grounded.candidate_reference(db,root,prompt);cold=time.perf_counter()-start;times=[]
    for _ in range(15):
        if hasattr(grounded,'reference_catalog'):grounded.reference_catalog.cache_clear()
        t=time.perf_counter();out=grounded.candidate_reference(db,root,prompt);times.append(time.perf_counter()-t);assert out==expected
    r=dict(cold_ms=cold*1000,warm_ms=statistics.median(times)*1000,repeats=len(times),reference=expected,files=48,functions_per_file=80)
    print(json.dumps(r))
