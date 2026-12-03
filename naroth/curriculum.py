"""Original generated coding curriculum; independent benchmark defined separately."""
import json, random
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def build():
    old=[json.loads(x) for x in (ROOT/'legacy.jsonl').read_text().splitlines()]
    train=list(old); val=[]
    def record(dest,s): dest.append({'text':s})
    names=['items','values','numbers','data','entries','scores','samples','counts','points','results','records','inputs','array','sequence','elements','digits','weights','prices','lengths','tokens','words','rows','cells','members','events','objects','indices','levels','sizes','measures','readings','marks','ratings','packets','codes','flags','errors','nodes','edges','tasks']
    ops={'total':'sum({v})','size':'len({v})','maximum':'max({v})','minimum':'min({v})','ordered':'sorted({v})','reverse':'{v}[::-1]','squares':'[x*x for x in {v}]','even':'[x for x in {v} if x % 2 == 0]','odd':'[x for x in {v} if x % 2 != 0]','unique':'list(dict.fromkeys({v}))','absolute':'[abs(x) for x in {v}]','positive':'[x for x in {v} if x > 0]','first':'{v}[0]','last':'{v}[-1]','mean':'sum({v}) / len({v})','nonempty':'bool({v})'}
    for i,v in enumerate(names):
        for j,(f,e) in enumerate(ops.items()):
            dest=val if i>=12 and (i*7+j)%11==0 else train
            record(dest,f'def {f}({v}):\n    return {e.format(v=v)}\n')
    pairs=[('a','b'),('x','y'),('left','right'),('first','second'),('width','height'),('n','m'),('i','j'),('alpha','beta'),('cost','tax'),('start','end'),('base','offset'),('low','high'),('p','q'),('lhs','rhs'),('old','new'),('u','v'),('current','target'),('numerator','denominator'),('red','blue')]
    for i,(a,b) in enumerate(pairs):
        for j,(f,op) in enumerate({'add':'+','subtract':'-','multiply':'*','divide':'/','remainder':'%','floor_divide':'//','equal':'==','less':'<','greater':'>','power':'**'}.items()):
            record(val if i>=7 and (i+j)%9==0 else train,f'def {f}({a}, {b}):\n    return {a} {op} {b}\n')
    for i,v in enumerate(['text','word','message','line','value','label','title','content','name','path','filename','phrase','query','symbol','key','description','body','source','output','sentence']):
        for j,m in enumerate(['strip','lower','upper','split','capitalize','casefold','rstrip','lstrip','swapcase','isalpha','isdigit','isalnum']):
            record(val if i>=8 and (i+j)%11==0 else train,f'def clean_{m}({v}):\n    return {v}.{m}()\n')
    for n in range(2,101):
        for f,op in [('times','*'),('plus','+'),('minus','-'),('mod','%')]:
            record(val if n>=62 and n%11==0 else train,f'def {f}_{n}(x):\n    return x {op} {n}\n')
        record(train,f'fn add_{n}(x: i32) -> i32 {{\n    x + {n}\n}}\n')
    for t in ['i32','i64','u32','u64','f32','f64']:
        for a,b in pairs[:7]:
            for f,op in [('add','+'),('subtract','-'),('multiply','*')]:
                record(train,f'fn {f}({a}: {t}, {b}: {t}) -> {t} {{\n    {a} {op} {b}\n}}\n')
    concepts={'variable':'A named reference to a value.','function':'A reusable block of code.','test':'A check of expected behavior.','checkpoint':'A saved state for recovery.','compiler':'A tool that translates source code.','loop':'A way to repeat operations.','repository':'A collection of source files and version history.','tokenizer':'A component that converts text into token identifiers.','hash':'A fixed-size digest of input data.','assertion':'A check that a condition is true.','stack':'A last-in first-out collection.','queue':'A first-in first-out collection.','parser':'A component that converts input into a structured representation.'}
    for q,a in concepts.items(): record(train,f'Question: What is a {q}?\nAnswer: {a}\n')
    # Remove duplicate strings and ensure validation does not occur verbatim in training.
    unique=lambda xs:list({x['text'].strip():x for x in xs}.values())
    train=unique(train); keys={x['text'].strip() for x in train}; val=[x for x in unique(val) if x['text'].strip() not in keys]
    random.Random(737).shuffle(train)
    for name,rows in [('corpus.jsonl',train),('validation.jsonl',val)]:
        (ROOT/name).write_text(''.join(json.dumps(r)+'\n' for r in rows))
    print(f'{len(train)} training records; {len(val)} separate validation records')
if __name__=='__main__':build()
