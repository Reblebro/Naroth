"""Native-model curriculum for composing ordinary Python expressions."""
import argparse, hashlib, json, keyword, random, string, signal, fcntl
from pathlib import Path
import torch
import native, balanced, focus, benchmark, strength_benchmark, retrieval_benchmark
from batch_decode import generate_many
ROOT=Path(__file__).resolve().parent
OPS=[('({a} + {b}) * {c}',3),('{a} + {b} * {c}',3),('min(max({a}, {b}), {c})',3),('{a} if {a} > {b} else {b}',2),('{b} - {a}',2),('{a} // {b} + {c}',3),('len({a}) + len({b})',2),('{a}.strip().lower()',1),('abs({a} - {b})',2),('{a} * {k} + {b}',2),('{a}[0] + {a}[-1]',1),('sum({a}) / len({a})',1),('({a} + {b}) / 2',2),('{a} % {k}',1),('{a} + {a} * {b}',2),('max({a}, {b}) - min({a}, {b})',2)]
def examples(count,seed,prefix):
    rng=random.Random(seed)
    def ident():
        while True:
            s=''.join(rng.choices(string.ascii_lowercase,k=rng.randint(2,4)))
            if not keyword.iskeyword(s) and s not in {'sum','min','max','len','abs','int','str','bool'}:return s
    rows=[]
    for i in range(count):
        pattern,n=OPS[i%len(OPS)]; names=[]
        while len(names)<2*n:
            v=ident()
            if v not in names:names.append(v)
        a,b=names[:n],names[n:]; f=prefix+ident();k=rng.randrange(2,100)
        def expr(args):return pattern.format(a=args[0],b=args[min(1,n-1)],c=args[-1],k=k)
        p=f'def {f}({", ".join(a)}): return {expr(a)}\ndef {f}({", ".join(b)}):\n    return '
        rows.append((p,expr(b)))
    rng.shuffle(rows);return rows

def encode(rows):
    out=[]
    for p,e in rows:
        ids=[native.BOS]+native.encode(p+e+'\n')+[native.EOS];y=ids[1:];n=len(native.encode(p));out.append((ids[:-1],[-100]*n+y[n:]))
    return out

def groups(fresh=False):
    return {'plain':benchmark.CASES,'reference':strength_benchmark.cases(), 'reference_fresh':strength_benchmark.cases(20261128,128), 'composition':examples(128,91829 if fresh else 91828,'audit_' if fresh else 'valid_')}

@torch.inference_mode()
def evaluate_model(m,sets):
    result={}
    for name,items in sets.items():
        generated=generate_many(m,[(p,80) for p,e in items],16);cases=[]
        for (p,e),g in zip(items,generated):
            g=g.strip().splitlines();g=g[0] if g else '';cases.append(dict(prompt=p,expected=e,actual=g,match=retrieval_benchmark.score(g,e)))
        result[name]=dict(correct=sum(x['match'] for x in cases),total=len(cases),cases=cases)
    return result

def digest():
    h=hashlib.sha256();h.update(Path(__file__).read_bytes());h.update((ROOT/'retrieval-train.jsonl').read_bytes());return h.hexdigest()

def train(a):
    a.output.mkdir(parents=True,exist_ok=True)
    with (a.output/'.intelligence.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);_train(a)

def _train(a):
    torch.set_num_threads(a.threads);rng=random.Random(42014);torch.manual_seed(42014)
    d=digest(); latest=a.output/'latest.pt';base=a.model
    if a.resume:
        m,c=native.load(latest)
        if c.get('objective')!='composition-v1' or c.get('corpus_sha256')!=d or c.get('batch')!=a.batch:raise ValueError('Incompatible training checkpoint')
        opt=torch.optim.AdamW(m.parameters());opt.load_state_dict(c['optimizer']);rng.setstate(c['rng']);torch.set_rng_state(c['torch_rng']);lineage=c['lineage'];best=c['best_score']
    else:
        if latest.exists():raise FileExistsError('Use --resume or a new output directory')
        m,c=native.load(base);opt=torch.optim.AdamW(m.parameters(),lr=a.lr);lineage={'sha256':hashlib.sha256(base.read_bytes()).hexdigest(),'step':c['step']};best=-1
    rows=balanced.masked_records(ROOT/'retrieval-train.jsonl');plain=[r for r in rows if native.decode(r[0]).count('\ndef ')==0];paired=[r for r in rows if native.decode(r[0]).count('\ndef ')==1];new=encode(examples(10000,91827,'learn_'));val=groups();val.pop('reference_fresh')
    def save(step):
        nonlocal best
        r=evaluate_model(m,val);scores={k:v['correct'] for k,v in r.items()};score=sum(scores.values());improved=score>best;best=max(score,best)
        obj=dict(config=m.config,model=m.state_dict(),optimizer=opt.state_dict(),step=step,objective='composition-v1',lineage=lineage,corpus_sha256=d,batch=a.batch,rng=rng.getstate(),torch_rng=torch.get_rng_state(),best_score=best,validation_loss=None,selection_scores=scores)
        native.save(obj,latest)
        if improved:native.save(obj,a.output/'best.pt')
        with (a.output/'metrics.jsonl').open('a') as f:f.write(json.dumps(dict(step=step,selection=scores,best=best))+'\n')
        print(step,scores,'best',best,flush=True)
    stopped=False
    def stop(*_):
        nonlocal stopped;stopped=True
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    if not a.resume:save(c['step'])
    for i in range(1,a.steps+1):
        m.train();opt.zero_grad(set_to_none=True)
        pool=rng.sample(new,a.batch//2)+rng.sample(plain,a.batch//4)+rng.sample(paired,a.batch-a.batch//2-a.batch//4)
        x,y=focus.batch(pool,rng,a.batch,m.config['context']);loss=balanced.selective_loss(m,x,y);loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1);opt.step()
        if stopped or i%a.every==0 or i==a.steps:save(c['step']+i)
        if stopped:break

def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='cmd',required=True);t=s.add_parser('train');t.add_argument('--model',type=Path,default=ROOT/'seed'/'best.pt');t.add_argument('--output',type=Path,required=True);t.add_argument('--resume',action='store_true');t.add_argument('--steps',type=int,default=600);t.add_argument('--every',type=int,default=150);t.add_argument('--threads',type=int,default=2);t.add_argument('--batch',type=int,default=16);t.add_argument('--lr',type=float,default=.0004)
    e=s.add_parser('benchmark');e.add_argument('models',nargs='+',type=Path);e.add_argument('--output',type=Path);a=p.parse_args()
    if a.cmd=='train':
        if min(a.steps,a.every,a.threads)<1 or a.batch<4 or a.lr<=0:p.error('Invalid training configuration')
        train(a)
    else:
        torch.set_num_threads(2);out=[]
        for path in a.models:
            m,c=native.load(path);r=evaluate_model(m,groups(True));out.append(dict(model=str(path),step=c['step'],groups=r));print(c['step'],{k:(v['correct'],v['total']) for k,v in r.items()},flush=True)
        if a.output:a.output.write_text(json.dumps(out,indent=2))
if __name__=='__main__':main()
