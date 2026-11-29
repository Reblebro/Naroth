"""Train identifier reuse without including any fixed benchmark prompts."""
import json,random,string
from pathlib import Path
from benchmark import CASES
ROOT=Path(__file__).resolve().parent
rng=random.Random(881)
blocked=set(' '.join(p for p,_ in CASES).replace('(',' ').replace(')',' ').replace(',',' ').replace(':',' ').split())
def name():
    while True:
        # Randomly composed names force copying rather than memorization.
        v=''.join(rng.choice(string.ascii_lowercase) for _ in range(rng.randint(2,8)))
        if v not in blocked and v not in {'if','in','as','is','or','and','for','not','def','try','with','else','class','from','pass','yield','global','return','lambda','raise','while','break','import','continue','del','except','finally','assert','nonlocal','async','await','match','case','type','sum','len','max','min','list','dict','bool','abs','sorted','range'}: return v
ops={'total':'sum({v})','size':'len({v})','maximum':'max({v})','minimum':'min({v})','ordered':'sorted({v})','reverse':'{v}[::-1]','squares':'[x*x for x in {v}]','even':'[x for x in {v} if x % 2 == 0]','odd':'[x for x in {v} if x % 2 != 0]','unique':'list(dict.fromkeys({v}))','absolute':'[abs(x) for x in {v}]','positive':'[x for x in {v} if x > 0]','first':'{v}[0]','last':'{v}[-1]','mean':'sum({v}) / len({v})','nonempty':'bool({v})'}
binary={'add':'+','subtract':'-','multiply':'*','divide':'/','remainder':'%','floor_divide':'//','equal':'==','less':'<','greater':'>','power':'**'}
methods=['strip','lower','upper','split','capitalize','casefold','rstrip','lstrip','swapcase','isalpha','isdigit','isalnum']
rows=[];valid=[]
for i in range(12000):
    a,b=name(),name(); t=i%4
    if t==0:
        f,e=rng.choice(list(ops.items())); s=f'def {f}({a}):\n    return {e.format(v=a)}\n'
    elif t==1:
        f,e=rng.choice(list(binary.items()));s=f'def {f}({a}, {b}):\n    return {a} {e} {b}\n'
    elif t==2:
        m=rng.choice(methods);s=f'def clean_{m}({a}):\n    return {a}.{m}()\n'
    else:
        f,op=rng.choice([('times','*'),('plus','+'),('minus','-'),('mod','%')]); num=rng.randrange(2,500)
        if num in {107,109,113,127}:continue
        s=f'def {f}_{num}({a}):\n    return {a} {op} {num}\n'
    (valid if i%100==0 else rows).append({'text':s})
# retain original curriculum to mitigate forgetting
rows.extend(json.loads(x) for x in (ROOT/'corpus.jsonl').read_text().splitlines())
train={x['text']:x for x in rows}; val={x['text']:x for x in valid if x['text'] not in train}
for path,data in [('copy-corpus.jsonl',train),('copy-validation.jsonl',val)]: (ROOT/path).write_text(''.join(json.dumps(x)+'\n' for x in data.values()))
print(len(train),len(val))
