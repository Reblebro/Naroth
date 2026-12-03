"""Fixed, separately authored benchmark. Never included in training."""
import ast, json, argparse
from pathlib import Path
import torch
import native
CASES=[('def add(orange, peach):\n    return ','orange + peach'),('def subtract(delta, gamma):\n    return ','delta - gamma'),('def multiply(rate, hours):\n    return ','rate * hours'),('def divide(distance, duration):\n    return ','distance / duration'),('def remainder(amount, divisor):\n    return ','amount % divisor'),('def floor_divide(amount, divisor):\n    return ','amount // divisor'),('def equal(foo, bar):\n    return ','foo == bar'),('def less(foo, bar):\n    return ','foo < bar'),('def greater(foo, bar):\n    return ','foo > bar'),('def power(radix, exponent):\n    return ','radix ** exponent'),('def total(inventory):\n    return ','sum(inventory)'),('def size(buckets):\n    return ','len(buckets)'),('def maximum(temperatures):\n    return ','max(temperatures)'),('def minimum(temperatures):\n    return ','min(temperatures)'),('def ordered(candidates):\n    return ','sorted(candidates)'),('def reverse(buffer):\n    return ','buffer[::-1]'),('def squares(heights):\n    return ','[x*x for x in heights]'),('def even(heights):\n    return ','[x for x in heights if x % 2 == 0]'),('def odd(heights):\n    return ','[x for x in heights if x % 2 != 0]'),('def positive(heights):\n    return ','[x for x in heights if x > 0]'),('def absolute(heights):\n    return ','[abs(x) for x in heights]'),('def unique(heights):\n    return ','list(dict.fromkeys(heights))'),('def first(heights):\n    return ','heights[0]'),('def last(heights):\n    return ','heights[-1]'),('def mean(heights):\n    return ','sum(heights) / len(heights)'),('def nonempty(heights):\n    return ','bool(heights)'),('def clean_upper(address):\n    return ','address.upper()'),('def clean_strip(caption):\n    return ','caption.strip()'),('def clean_lower(greeting):\n    return ','greeting.lower()'),('def clean_split(paragraph):\n    return ','paragraph.split()'),('def clean_isdigit(serial):\n    return ','serial.isdigit()'),('def clean_casefold(identifier):\n    return ','identifier.casefold()'),('def clean_lstrip(identifier):\n    return ','identifier.lstrip()'),('def clean_swapcase(identifier):\n    return ','identifier.swapcase()'),('def times_107(x):\n    return ','x * 107'),('def plus_109(x):\n    return ','x + 109'),('def minus_113(x):\n    return ','x - 113'),('def mod_127(x):\n    return ','x % 127')]

def run(path):
    torch.set_num_threads(2); m,c=native.load(path); out=[]
    for p,e in CASES:
        gen=m.generate(p,80).strip().splitlines(); g=gen[0] if gen else ''
        try: match=ast.dump(ast.parse(g,mode='eval'))==ast.dump(ast.parse(e,mode='eval')); valid=True
        except SyntaxError: match=valid=False
        out.append(dict(prompt=p,expected=e,actual=g,match=match,valid=valid))
    return dict(model=str(path),step=c['step'],total=len(out),matched=sum(x['match'] for x in out),valid=sum(x['valid'] for x in out),cases=out)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('model',type=Path);p.add_argument('--output',type=Path);a=p.parse_args();r=run(a.model); print({k:v for k,v in r.items() if k!='cases'}); a.output and a.output.write_text(json.dumps(r,indent=2))
