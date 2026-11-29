"""Measure and select a CPU inference configuration, with reference-output checks."""
import argparse, hashlib, json, os, statistics, tempfile, time
from pathlib import Path
import settings, hardware
PROMPTS=(('def add(x, y):\n    return ',48),('def clean_strip(address):\n    return ',48),('def add(a,b): return a+b\ndef add(x, y):\n    return ',48),('a'*185,16))
PROFILE=settings.HOME/'runtime-profile-v10.json'
def digest(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def fingerprint(path,report):
    import torch
    return dict(model_sha256=digest(path),hardware=hardware.signature(report),torch_version=str(torch.__version__),runtime_version=2)
def save_profile(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.profile-')
    try:
        with os.fdopen(fd,'w') as f:json.dump(data,f,indent=2);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def selection(path,report,profile=PROFILE):
    fallback=dict(threads=min(2,report['cpu_budget']),backend='baseline',source='conservative default')
    try:
        p=json.loads(Path(profile).read_text());s=p['selected'];threads=s['threads'];backend=s['backend']
        if p['fingerprint']!=fingerprint(path,report) or type(threads)!=int or threads not in hardware.candidates(report) or backend not in ('cached','baseline') or s['matches_reference'] is not True:return fallback
        return dict(threads=threads,backend=backend,source='measured profile')
    except (OSError,KeyError,ValueError,TypeError):return fallback
def load_for_inference(path,profile=PROFILE):
    import native,torch
    report=hardware.inventory(settings.HOME);choice=selection(path,report,profile)
    torch.set_num_threads(choice['threads']);m,c=native.load(path);m.decode_backend=choice['backend'];return m,c
def tune(path,profile=PROFILE,repeats=3):
    import native,torch
    if not 1<=repeats<=10:raise ValueError('Repeats must be 1–10')
    report=hardware.inventory(settings.HOME);fp=fingerprint(path,report);torch.set_num_threads(1);m,_=native.load(path)
    if m.config['context']<192:raise ValueError('This tuning workload requires a context of at least 192 bytes')
    expected=[m.generate_baseline(p,n) for p,n in PROMPTS];rows=[]
    for threads in hardware.candidates(report):
        torch.set_num_threads(threads)
        for backend in ('baseline','cached'):
            m.decode_backend=backend;observed=[m.generate(p,n) for p,n in PROMPTS];match=observed==expected
            timings=[]
            for _ in range(repeats):
                start=time.perf_counter();outputs=[m.generate(p,n) for p,n in PROMPTS];timings.append(time.perf_counter()-start);match=match and outputs==expected
            rows.append(dict(threads=threads,backend=backend,median_seconds=statistics.median(timings),seconds=timings,matches_reference=match))
    eligible=[r for r in rows if r['matches_reference']]
    if not eligible:raise RuntimeError('No configuration matched the reference')
    best=min(eligible,key=lambda r:r['median_seconds']);result=dict(fingerprint=fp,selected=best,results=rows,repeats=repeats,prompts=len(PROMPTS),scope='Small greedy decode workload; not a guarantee for all prompts, sampling, battery use or training.')
    if fingerprint(path,hardware.inventory(settings.HOME))!=fp:raise RuntimeError('Model or hardware allocation changed during tuning')
    save_profile(profile,result);return result
def record_profile(db,topic,result):
    """Share the actual measurements as a canonical knowledge record, not a copy per topic."""
    import topics
    topics.create(db,topic)
    body=json.dumps(result,sort_keys=True,ensure_ascii=False,indent=2)
    selected=result['selected'];summary=f"Measured CPU inference: {selected['backend']}, {selected['threads']} threads."
    # Knowledge record and checkpoint commit together.
    with topics.dbopen(db,True) as conn:
        tid=topics.name_id(conn,topic);h=topics.put_blob(conn,body);title='Native inference runtime measurement'
        conn.execute('INSERT OR IGNORE INTO knowledge(kind,title,digest) VALUES(?,?,?)',('test',title,h))
        kid=conn.execute('SELECT id FROM knowledge WHERE kind=? AND title=? AND digest=?',('test',title,h)).fetchone()[0]
        conn.execute('INSERT OR IGNORE INTO topic_knowledge VALUES(?,?)',(tid,kid))
        cp=topics.checkpoint_in_transaction(conn,tid,summary,'Retune after changing hardware or neural weights; verify accuracy on representative workloads.')
    return {'topic':topic,'knowledge':kid,'checkpoint':cp}

def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='cmd',required=True);s.add_parser('hardware');s.add_parser('runtime-show');t=s.add_parser('runtime-tune');t.add_argument('--model',type=Path,default=settings.HOME/'development-v49'/'best.pt');t.add_argument('--repeats',type=int,default=3);t.add_argument('--profile',type=Path,default=PROFILE);t.add_argument('--record-topic');t.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite');a=p.parse_args()
    if a.cmd=='hardware':r=hardware.inventory(settings.HOME)
    elif a.cmd=='runtime-show':
        try:r=json.loads(PROFILE.read_text())
        except FileNotFoundError:r={'status':'not tuned','default':'baseline, up to 2 threads'}
    else:
        r=tune(a.model,a.profile,a.repeats)
        if a.record_topic:r={**r,"waypoint":record_profile(a.db,a.record_topic,r)}
    print(json.dumps(r,indent=2))
if __name__=='__main__':main()
