"""Targeted comparison on identical static educational examples."""
import argparse, importlib.util, json, random
from pathlib import Path
import function_flow, flow_demo39

def load_previous(path):
    spec=importlib.util.spec_from_file_location('previous_flow',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

def benchmark(previous):
    rng=random.Random(4007); rows=[]
    for i in range(120):
        h,m,p,q,x,y,z,a,b,c=rng.sample(['alpha','beta','gamma','delta','epsilon','zeta','eta','theta','iota','kappa','lambda_','mu','nu','xi','omicron','pi','rho','sigma','tau'],10)
        mode=i%6;chosen,other=rng.sample([x,y],2)
        if mode==0:
            src=f'def {m}({p},{x},{y}):\n    return {chosen} if {p}>0 else {other}\n';v=[x,y];ctrl=[p]
        elif mode==1:
            src=f'def {m}({p},{x},{y}):\n    {z}={other}\n    if {p}:\n        {z}={chosen}\n    return {z}\n';v=[x,y];ctrl=[p]
        elif mode==2:
            src=f'def {h}({a},{b},{c}):\n    if {c}:\n        {z}={a}\n    else:\n        {z}={b}\n    return {z}\ndef {m}({p},{x},{y}):\n    return {h}({chosen},{other},{p})\n';v=[x,y];ctrl=[p]
        elif mode==3:
            src=f'def {m}({p},{q},{x},{y}):\n    return ({chosen} if {q} else {other}) if {p} else {chosen}\n';v=[x,y];ctrl=[p,q]
        elif mode==4:
            src=f'def {m}({p},{x},{y}):\n    if {p}:\n        {z}={chosen}\n    else:\n        {z}={other}\n    {z}={chosen}\n    return {z}\n';v=[chosen];ctrl=[]
        else:
            src=f'def {m}({p},{x},{y}):\n    return {p} if {p}>{x} else {chosen}\n';v=[p,chosen];ctrl=[p,x]
        def evaluate(mod):
            try:r=mod.analyze(src,m)
            except ValueError as e:return dict(supported=False,correct=False,reason=str(e))
            return dict(supported=True,correct=r.get('value_inputs')==v and r.get('control_inputs')==ctrl,value_inputs=r.get('value_inputs'),control_inputs=r.get('control_inputs'))
        rows.append(dict(family=['ternary','conditional assignment','helper branches','nested choice','overwritten branch','dual role'][mode],source=src,entry=m,expected=dict(value_inputs=v,control_inputs=ctrl),before=evaluate(previous),after=evaluate(function_flow)))
    legacy=flow_demo39.benchmark()['rows']; old=0;new=0;equal=0
    for r in legacy:
        a=previous.analyze(r['source'],r['entry']);b=function_flow.analyze(r['source'],r['entry']);e=r['expected']
        for report,is_old in [(a,True),(b,False)]:
            correct=report['return_inputs']==e['inputs'] and report['returned']['owner']==e['owner'] and report['returned']['kind']==e['kind']
            if is_old:old+=correct
            else:new+=correct
        equal+=all(a[k]==b[k] for k in ['nodes','calls','returned','return_inputs','return_nodes','steps'])
    return dict(scope='Targeted synthetic static value and control provenance; not broad intelligence',total=len(rows),before_supported=sum(r['before']['supported'] for r in rows),after_supported=sum(r['after']['supported'] for r in rows),before_correct=sum(r['before']['correct'] for r in rows),after_correct=sum(r['after']['correct'] for r in rows),legacy_total=len(legacy),legacy_before=old,legacy_after=new,legacy_graphs_identical=equal,rows=rows)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('previous',type=Path);a=p.parse_args();r=benchmark(load_previous(a.previous));Path('flow-benchmark-v40.json').write_text(json.dumps(r,indent=2));print({k:v for k,v in r.items() if k!='rows'})
