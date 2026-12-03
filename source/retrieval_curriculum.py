"""Reproducible synthetic reference-conditioned curriculum, distinct from benchmark."""
import json, random, keyword, string
from pathlib import Path
ROOT=Path(__file__).resolve().parent
OPS=[('{a} + {b}',2),('{a} - {b}',2),('{a} * {b}',2),('{a} // {b}',2),('{a} % {b}',2),('{a} < {b}',2),('{a} == {b}',2),('len({a})',1),('sum({a})',1),('max({a})',1),('min({a})',1),('{a}.strip()',1),('{a}.upper()',1),('{a}.lower()',1),('{a}[::-1]',1),('abs({a})',1),('bool({a})',1),('sorted({a})',1)]
def build(count,seed,prefix):
    rng=random.Random(seed); out=[]
    def name():
        while True:
            v=''.join(rng.choice(string.ascii_lowercase) for _ in range(rng.randint(2,5)))
            if not keyword.iskeyword(v) and v not in {'len','sum','min','max','abs','bool','list','dict'}:return v
    for i in range(count):
        expr,n=rng.choice(OPS); f=prefix+name(); names=set()
        while len(names)<2*n:names.add(name())
        names=sorted(names); rng.shuffle(names); src=names[:n]; dst=names[n:]
        def render(args):return expr.format(a=args[0],b=args[-1])
        ref=f'def {f}({", ".join(src)}): return {render(src)}'
        prompt=f'def {f}({", ".join(dst)}):\n    return '
        out.append({'text':ref+'\n'+prompt+render(dst)+'\n'})
    return out
if __name__=='__main__':
    train=build(7000,381,'learn_'); valid=build(100,991,'valid_')
    replay=[json.loads(x) for x in (ROOT/'copy-corpus.jsonl').read_text().splitlines()]
    random.Random(16).shuffle(replay); train+=replay[:5000]
    for name,rows in [('retrieval-train.jsonl',train),('retrieval-validation.jsonl',valid)]:
        (ROOT/name).write_text(''.join(json.dumps(r)+'\n' for r in rows))
    print(len(train),len(valid))
