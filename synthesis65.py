"""Bounded list-program synthesis and compositional language parsing.
All evaluation uses trusted integer operations; generated source is never executed.
"""
import ast
import re
import keyword
from collections import deque

# A typed, composable library; each step maps an integer sequence to another
# sequence, or terminates in an integer. No arbitrary expressions or callbacks.
MAP = {'square': ('x * x', lambda x: x*x), 'double': ('x * 2', lambda x: x*2),
       'negate': ('-x', lambda x: -x), 'absolute': ('abs(x)', abs),
       'increment': ('x + 1', lambda x: x+1)}
FILTER = {'even': ('x % 2 == 0', lambda x: x%2==0), 'odd': ('x % 2 != 0', lambda x: x%2!=0),
          'positive': ('x > 0', lambda x: x>0), 'negative': ('x < 0', lambda x: x<0),
          'nonzero': ('x != 0', lambda x: x!=0)}
SEQ = ('reverse', 'sort', 'distinct')
REDUCE = ('sum', 'count', 'product')
OPS = tuple('map:'+k for k in MAP) + tuple('filter:'+k for k in FILTER) + SEQ + REDUCE
MAX_STATES = 12000


def step(op, values):
    if op.startswith('map:'):
        return tuple(MAP[op[4:]][1](x) for x in values)
    if op.startswith('filter:'):
        return tuple(x for x in values if FILTER[op[7:]][1](x))
    if op == 'reverse': return values[::-1]
    if op == 'sort': return tuple(sorted(values))
    if op == 'distinct': return tuple(dict.fromkeys(values))
    if op == 'sum': return sum(values)
    if op == 'count': return len(values)
    if op == 'product':
        out = 1
        for x in values: out *= x
        return out
    raise ValueError('unknown operation')


def checked_input(xs):
    if type(xs) not in (list, tuple) or len(xs)>16 or any(type(x) is not int or abs(x)>100 for x in xs):
        raise ValueError('expected at most 16 integers in [-100,100]')
    return tuple(xs)


def checked_output(y):
    if type(y) is int and y.bit_length()<=256: return y
    if type(y) in (list,tuple) and len(y)<=16 and all(type(x) is int and x.bit_length()<=256 for x in y): return tuple(y)
    raise ValueError('unsupported output')


def run(program, values):
    out = checked_input(values)
    if len(program)>4: raise ValueError('program too long')
    for op in program:
        if type(out) is not tuple: raise ValueError('terminal operation')
        out = checked_output(step(op, out))
    return out


def source(program, name='f', arg='values', loop=False):
    if any(not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*', s) or keyword.iskeyword(s) or s in {'x','sum','len','abs','sorted','dict','list'} for s in (name,arg)) or name==arg:
        raise ValueError('invalid or reserved identifier')
    if len(program)>4: raise ValueError('program too long')
    lines = ['def '+name+'('+arg+'):', '    xdata = list('+arg+')']
    for index, op in enumerate(program):
        if op.startswith('map:'):
            if loop: lines += ['    temp = []','    for x in xdata:','        temp.append('+MAP[op[4:]][0]+')','    xdata = temp']
            else: lines.append('    xdata = ['+MAP[op[4:]][0]+' for x in xdata]')
        elif op.startswith('filter:'):
            if loop: lines += ['    temp = []','    for x in xdata:','        if '+FILTER[op[7:]][0]+':','            temp.append(x)','    xdata = temp']
            else: lines.append('    xdata = [x for x in xdata if '+FILTER[op[7:]][0]+']')
        elif op == 'reverse': lines.append('    xdata = xdata[::-1]')
        elif op == 'sort': lines.append('    xdata = sorted(xdata)')
        elif op == 'distinct': lines.append('    xdata = list(dict.fromkeys(xdata))')
        elif op == 'sum':
            if loop: lines += ['    result = 0','    for x in xdata:','        result += x','    xdata = result']
            else: lines.append('    xdata = sum(xdata)')
        elif op == 'count':
            if loop: lines += ['    result = 0','    for x in xdata:','        result += 1','    xdata = result']
            else: lines.append('    xdata = len(xdata)')
        elif op == 'product': lines += ['    result = 1','    for x in xdata:','        result *= x','    xdata = result']
        else: raise ValueError('unknown operation')
        if op in REDUCE and index != len(program)-1: raise ValueError('terminal operation')
    lines.append('    return xdata')
    code = '\n'.join(lines)+'\n'
    compile(ast.parse(code), '<seth-proposal>', 'exec', dont_inherit=True)
    return code


def synthesize(examples, max_steps=4):
    """Breadth-first search with memoized observational equivalence.
    Returns the shortest found hypothesis, not proof of intent or correctness.
    """
    if type(examples) not in (tuple,list) or not 2<=len(examples)<=8 or type(max_steps) is not int or not 1<=max_steps<=4:
        raise ValueError('expected 2-8 examples and 1-4 steps')
    start = tuple(checked_input(x) for x,y in examples)
    target = tuple(checked_output(y) for x,y in examples)
    queue = deque([((),start)])
    seen = {start}
    expanded = 0
    while queue and expanded<MAX_STATES:
        program, vector = queue.popleft()
        if vector==target:
            return {'status':'candidate', 'program':list(program), 'code':source(program), 'states':expanded, 'verified':False}
        if len(program)>=max_steps or not all(type(x) is tuple for x in vector): continue
        expanded += 1
        for op in OPS:
            try: v = tuple(checked_output(step(op,x)) for x in vector)
            except ValueError: continue
            if v not in seen:
                if len(seen)>=MAX_STATES: continue
                seen.add(v); queue.append((program+(op,),v))
    return {'status':'not found within bounds','program':None,'code':None,'states':expanded,'verified':False}

# Explicit language grammar: optional polite prefix, reducer, mapping, filter,
# followed by the input name. Full match or abstain, never guess unknown words.
GRAMMAR = re.compile(r'(?:please )?(?:(?P<reduce>sum|total|count|multiply|product of) |(?P<collect>collect|return|list) )(?:all )?(?:(?P<map>squares of|doubles of|absolute values of|negations of|increments of) )?(?:(?P<filter>even|odd|positive|negative|nonzero) )?(?:integers|numbers|values|items) (?:in|from) (?P<arg>[A-Za-z_][A-Za-z_0-9]*)(?: using (?:a )?loop)?[.!]?', re.I|re.ASCII)


def describe(message, name='f'):
    if not isinstance(message,str) or len(message)>512: return None
    m=GRAMMAR.fullmatch(message.strip())
    if not m: return None
    v=m.groupdict(); program=[]
    if v['filter']: program.append('filter:'+v['filter'].lower())
    if v['map']: program.append('map:'+{'squares of':'square','doubles of':'double','absolute values of':'absolute','negations of':'negate','increments of':'increment'}[v['map'].lower()])
    if v['reduce']: program.append({'sum':'sum','total':'sum','count':'count','multiply':'product','product of':'product'}[v['reduce'].lower()])
    try: code=source(program,name,v['arg'],loop='using ' in message.strip().lower())
    except ValueError: return None
    return {'status':'candidate','program':program,'code':code,'verified':False}
