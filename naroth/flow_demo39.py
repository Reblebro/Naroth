"""Reproducible targeted comprehension exercise; fixed templates, randomized names and wiring."""
import json, random
from pathlib import Path
import function_flow, reading_trace

def benchmark():
    rng=random.Random(3902);rows=[]
    for i in range(120):
        h,k,m,x,y,a,b,c,d=rng.sample(['alpha','beta','gamma','delta','epsilon','zeta','eta','theta','iota','kappa','lambda_','mu','nu','xi','omicron','pi','rho','sigma','tau'],9)
        mode=i%4
        if mode==0:
            chosen=rng.choice([x,y]);other=y if chosen==x else x
            src=f'def {h}({a},{b}):\n    return {a}\ndef {m}({x},{y}):\n    return {h}({chosen},{other})\n'; expected=[chosen];owner=m;kind='input'
        elif mode==1:
            src=f'def {h}({a},{b}):\n    return {a}+{b}\ndef {k}({c}):\n    return {c}*2\ndef {m}({x},{y}):\n    return {k}({h}({x},{y}))\n';expected=[x,y];owner=k;kind='operation'
        elif mode==2:
            chosen=rng.choice([x,y]);other=y if chosen==x else x
            src=f'def {h}({a},{b}):\n    {c}={a}\n    {a}={b}\n    return {c}\ndef {m}({x},{y}):\n    return {h}({chosen},{other})\n';expected=[chosen];owner=m;kind='input'
        else:
            chosen=rng.choice([x,y]);other=y if chosen==x else x
            src=f'def {h}({a}):\n    return {a}*{a}\ndef {m}({x},{y}):\n    {c}={h}({other})\n    {d}={h}({chosen})\n    return {d}\n';expected=[chosen];owner=h;kind='operation'
        try: reading_trace.trace(src);old_status='unexpected accepted (not comparable)'
        except ValueError:old_status='unsupported'
        r=function_flow.analyze(src,m);after=(r['return_inputs']==expected and r['returned']['owner']==owner and r['returned']['kind']==kind)
        rows.append(dict(family=['argument mapping','nested helpers','reassignment','discarded result'][mode],source=src,entry=m,expected=dict(inputs=expected,owner=owner,kind=kind),actual=dict(inputs=r['return_inputs'],owner=r['returned']['owner'],kind=r['returned']['kind']),v38=old_status,correct=after))
    return dict(scope='Targeted synthetic multi-function comprehension; not broad intelligence or independent software development',v38_supported=sum(r['v38']!='unsupported' for r in rows),v39_correct=sum(r['correct'] for r in rows),total=len(rows),rows=rows)
if __name__=='__main__':
    result=benchmark();Path('flow-benchmark-v39.json').write_text(json.dumps(result,indent=2));print({k:v for k,v in result.items() if k!='rows'})
