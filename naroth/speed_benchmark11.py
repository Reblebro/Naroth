"""Reproducible v0.10/v0.11 comparisons. Run from either version's source.
Storage benchmark imports the selected source in a separate process.
"""
import argparse, json, statistics, tempfile, time, contextlib, sys, resource, zipfile, stat
from pathlib import Path, PurePosixPath

MAX_ARCHIVE_MEMBERS=10000
MAX_ARCHIVE_FILE=8*1024*1024
MAX_ARCHIVE_TOTAL=128*1024*1024

def extract_archive(archive,dest):
    """Extract regular files only, with bounded paths and sizes."""
    base=dest.resolve();members=0;total=0
    with zipfile.ZipFile(archive) as z:
        infos=z.infolist()
        if len(infos)>MAX_ARCHIVE_MEMBERS:raise ValueError('archive has too many members')
        for info in infos:
            name=info.filename;parts=name.split('/')
            if info.is_dir() and parts and parts[-1]=='':parts=parts[:-1]
            if (not name or '\x00' in name or '\\' in name or PurePosixPath(name).is_absolute()
                    or not parts or any(p in ('','.','..') for p in parts)):
                raise ValueError('unsafe archive path')
            if info.is_dir():continue
            mode=(info.external_attr>>16)&0xFFFF
            if stat.S_IFMT(mode) not in (0,stat.S_IFREG):raise ValueError('unsafe archive member type')
            if info.file_size<0 or info.file_size>MAX_ARCHIVE_FILE:raise ValueError('archive member too large')
            members+=1;total+=info.file_size
            if members>MAX_ARCHIVE_MEMBERS:raise ValueError('archive has too many members')
            if total>MAX_ARCHIVE_TOTAL:raise ValueError('archive too large')
            out=base.joinpath(*parts)
            if out.is_symlink() or not out.resolve(strict=False).is_relative_to(base):raise ValueError('unsafe archive path')
            out.parent.mkdir(parents=True,exist_ok=True);written=0
            with z.open(info) as src,out.open('xb') as dst:
                while True:
                    chunk=src.read(1024*1024)
                    if not chunk:break
                    written+=len(chunk)
                    if written>MAX_ARCHIVE_FILE or written>info.file_size:raise ValueError('archive member too large')
                    dst.write(chunk)

def median(fn, n=9):
    samples=[];out=None
    for _ in range(n):
        t=time.perf_counter();out=fn();samples.append((time.perf_counter()-t)*1000)
    return dict(median_ms=statistics.median(samples),samples_ms=samples),out

def storage(source, archive=None):
    sys.path.insert(0,str(source));import waypoints,grounded,topics
    with tempfile.TemporaryDirectory() as d:
        d=Path(d);root=d/'project';root.mkdir();db=d/'db';files=600
        for i in range(files):
            (root/f'file_{i:04}.py').write_text('\n'.join(f'def f_{i}_{j}(a,b): return a + b + {i+j}' for j in range(80))+'\n'+('def add(a,b): return a+b\n' if i==4 else ''))
        t=time.perf_counter();first=waypoints.index(db,root);initial=(time.perf_counter()-t)*1000
        assert first['changed']==files
        nochange,out=median(lambda:waypoints.index(db,root));assert out['changed']==0
        p=root/'file_0004.py';body=p.read_text();n=0
        def edits():
            nonlocal n;n+=1;p.write_text(body+f'# changed {n}\n');return waypoints.index(db,root)
        changed,out=median(edits);assert out['changed']==1
        # Restore source and verify the canonical catalog is not recomputed.
        p.write_text(body);waypoints.index(db,root)
        prompt='def add(x,y):\n    return ';t=time.perf_counter();ref=grounded.candidate_reference(db,root,prompt);cold=(time.perf_counter()-t)*1000
        def lookup():
            grounded.reference_catalog.cache_clear();return grounded.candidate_reference(db,root,prompt)
        warm,out=median(lookup,15);assert out==ref and out[0]['path']=='file_0004.py'
        topics.create(db,'Project');topics.register(db,'Project',root)
        tsearch,out=median(lambda:topics.search(db,'Project','missing_symbol_zqx'),7);assert out==[]
        with contextlib.closing(waypoints.connect(db)) as c:
            revisions=c.execute('SELECT count(*) FROM revisions').fetchone()[0];chunks=c.execute('SELECT count(*) FROM search').fetchone()[0]
        result=dict(files=files,functions_per_file=80,initial_index_ms=initial,unchanged_scan=nochange,one_edit_scan=changed,cold_catalog_ms=cold,warm_reference=warm,absent_topic_query=tsearch,reference=ref,revisions=revisions,chunks=chunks,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,integrity=topics.verify(db))
        if archive:
            real=d/'scale';real.mkdir()
            extract_archive(archive,real)
            realdb=d/'real.db';topics.create(realdb,'!Scale');indexed=topics.register(realdb,'!Scale',real);t,out=median(lambda:topics.search(realdb,'!Scale','witness pose'),9)
            result['scale']=dict(indexed=indexed,topic_search=t,matches=[(r['path'],r['score'],r['start_line']) for r in out],integrity=topics.verify(realdb))
        return result

def inference():
    import torch,native,fast_decode,batch_decode,benchmark,retrieval_curriculum
    torch.set_num_threads(2);m,c=native.load(Path(__file__).parent/'seed/best.pt');m.eval()
    req=[(p,80) for p,e in benchmark.CASES]+[(r+'\n'+h+'\n    return ',48) for r,h,last in (i['text'].splitlines() for i in retrieval_curriculum.build(48,62397,'check_'))]
    fresh=[(r+'\n'+h+'\n    return ',48) for r,h,last in (i['text'].splitlines() for i in retrieval_curriculum.build(128,890123,'speed_'))]
    result={}
    for name,requests in [('previous_86',req),('additional_128',fresh)]:
        expected=[m.generate_baseline(p,n) for p,n in requests];rows=[]
        methods=[('sequential_baseline',lambda:[m.generate_baseline(p,n) for p,n in requests]),('sequential_cached',lambda:[fast_decode.generate(m,p,n) for p,n in requests])]+[(f'batch_{size}',lambda size=size:batch_decode.generate_many(m,requests,size)) for size in (4,8,16,32)]
        # Rotate ordering to reduce warmup bias.
        samples={label:[] for label,_ in methods};match={label:True for label,_ in methods}
        for repeat in range(5):
            for label,fn in methods[repeat:]+methods[:repeat]:
                t=time.perf_counter();outputs=fn();samples[label].append((time.perf_counter()-t)*1000);match[label]&=outputs==expected
        for label,_ in methods:
            assert match[label],(name,label);rows.append(dict(method=label,median_ms=statistics.median(samples[label]),samples_ms=samples[label],all_outputs_identical=match[label]))
        result[name]=dict(prompts=len(requests),rows=rows)
    return dict(threads=2,step=c['step'],torch=str(torch.__version__),workloads=result,scope='CPU greedy batch throughput, not individual response latency or measured energy.')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['storage','inference']);p.add_argument('--source',type=Path,default=Path(__file__).parent);p.add_argument('--archive',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args();r=storage(a.source,a.archive) if a.mode=='storage' else inference();a.output.write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2))
