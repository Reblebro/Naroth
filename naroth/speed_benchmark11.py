"""Reproducible v0.10/v0.11 comparisons. Run from either version's source.
Storage benchmark imports the selected source in a separate process.
"""
import argparse, json, statistics, tempfile, time, contextlib, sys, resource, zipfile
from pathlib import Path

def median(fn, n=9, clock=None):
    now=time.perf_counter if clock is None else clock
    samples=[];out=None
    for _ in range(n):
        t=now();out=fn();samples.append((now()-t)*1000)
    return dict(median_ms=statistics.median(samples),samples_ms=samples),out

def storage(source=None, archive=None, clock=None, usage=None, files=600, functions_per_file=80):
    if source is None:source=Path(__file__).resolve().parent
    now=time.perf_counter if clock is None else clock
    sys.path.insert(0,str(source));import waypoints,grounded,topics
    with tempfile.TemporaryDirectory() as d:
        d=Path(d);root=d/'project';root.mkdir();db=d/'db'
        for i in range(files):
            (root/f'file_{i:04}.py').write_text('\n'.join(f'def f_{i}_{j}(a,b): return a + b + {i+j}' for j in range(functions_per_file))+'\n'+('def add(a,b): return a+b\n' if i==4 else ''))
        t=now();first=waypoints.index(db,root);initial=(now()-t)*1000
        assert first['changed']==files
        nochange,out=median(lambda:waypoints.index(db,root),clock=now);assert out['changed']==0
        p=root/'file_0004.py';body=p.read_text();n=0
        def edits():
            nonlocal n;n+=1;p.write_text(body+f'# changed {n}\n');return waypoints.index(db,root)
        changed,out=median(edits,clock=now);assert out['changed']==1
        # Restore source and verify the canonical catalog is not recomputed.
        p.write_text(body);waypoints.index(db,root)
        prompt='def add(x,y):\n    return ';t=now();ref=grounded.candidate_reference(db,root,prompt);cold=(now()-t)*1000
        def lookup():
            grounded.reference_catalog.cache_clear();return grounded.candidate_reference(db,root,prompt)
        warm,out=median(lookup,15,clock=now);assert out==ref and out[0]['path']=='file_0004.py'
        topics.create(db,'Project');topics.register(db,'Project',root)
        tsearch,out=median(lambda:topics.search(db,'Project','missing_symbol_zqx'),7,clock=now);assert out==[]
        with contextlib.closing(waypoints.connect(db)) as c:
            revisions=c.execute('SELECT count(*) FROM revisions').fetchone()[0];chunks=c.execute('SELECT count(*) FROM search').fetchone()[0]
        usage_value=resource.getrusage(resource.RUSAGE_SELF) if usage is None else usage()
        result=dict(files=files,functions_per_file=functions_per_file,initial_index_ms=initial,unchanged_scan=nochange,one_edit_scan=changed,cold_catalog_ms=cold,warm_reference=warm,absent_topic_query=tsearch,reference=ref,revisions=revisions,chunks=chunks,peak_rss_kib=usage_value.ru_maxrss,integrity=topics.verify(db))
        if archive:
            real=d/'scale';real.mkdir()
            with zipfile.ZipFile(archive) as z:z.extractall(real)
            realdb=d/'real.db';topics.create(realdb,'!Scale');indexed=topics.register(realdb,'!Scale',real);t,out=median(lambda:topics.search(realdb,'!Scale','witness pose'),9,clock=now)
            result['scale']=dict(indexed=indexed,topic_search=t,matches=[(r['path'],r['score'],r['start_line']) for r in out],integrity=topics.verify(realdb))
        return result

def inference(components=None):
    if components is None:
        import torch,native,fast_decode,batch_decode,benchmark,retrieval_curriculum
        torch.set_num_threads(2);m,c=native.load(Path(__file__).parent/'seed/best.pt');m.eval()
        req=[(p,80) for p,e in benchmark.CASES]+[(r+'\n'+h+'\n    return ',48) for r,h,last in (i['text'].splitlines() for i in retrieval_curriculum.build(48,62397,'check_'))]
        fresh=[(r+'\n'+h+'\n    return ',48) for r,h,last in (i['text'].splitlines() for i in retrieval_curriculum.build(128,890123,'speed_'))]
        torch_version=str(torch.__version__);step=c['step'];now=time.perf_counter
    else:
        m=components['model'];m.eval()
        fast_decode=components['fast_decode'];batch_decode=components['batch_decode']
        req=components['requests'];fresh=components['fresh']
        torch_version=str(components['torch_version']);step=components['step']
        now=components.get('clock',time.perf_counter)
    result={}
    for name,requests in [('previous_86',req),('additional_128',fresh)]:
        expected=[m.generate_baseline(p,n) for p,n in requests];rows=[]
        methods=[('sequential_baseline',lambda:[m.generate_baseline(p,n) for p,n in requests]),('sequential_cached',lambda:[fast_decode.generate(m,p,n) for p,n in requests])]+[(f'batch_{size}',lambda size=size:batch_decode.generate_many(m,requests,size)) for size in (4,8,16,32)]
        # Rotate ordering to reduce warmup bias.
        samples={label:[] for label,_ in methods};match={label:True for label,_ in methods}
        for repeat in range(5):
            for label,fn in methods[repeat:]+methods[:repeat]:
                t=now();outputs=fn();samples[label].append((now()-t)*1000);match[label]&=outputs==expected
        for label,_ in methods:
            assert match[label],(name,label);rows.append(dict(method=label,median_ms=statistics.median(samples[label]),samples_ms=samples[label],all_outputs_identical=match[label]))
        result[name]=dict(prompts=len(requests),rows=rows)
    return dict(threads=2,step=step,torch=torch_version,workloads=result,scope='CPU greedy batch throughput, not individual response latency or measured energy.')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['storage','inference']);p.add_argument('--source',type=Path,default=Path(__file__).parent);p.add_argument('--archive',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args();r=storage(a.source,a.archive) if a.mode=='storage' else inference();a.output.write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2))
