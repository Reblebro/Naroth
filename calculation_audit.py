"""Detached test-suite adequacy audit for supplied ordinary scalar calculations.
No code execution, generated repairs, project traversal, or file changes.
The supplied domain is an audit domain, not an independent held-out score.
"""
import argparse
import itertools
import json
import math
import behavior as b
import calculation_review as cr
import repair_review as rr

MAX_VARIANTS = 16


def audit(reference, variants, suite, axes, *, literal_loops=False):
    suite = b.validate_spec(suite)
    name = suite['function']
    if type(variants) is not dict or not 1 <= len(variants) <= MAX_VARIANTS:
        raise ValueError('Supply 1–16 named alternatives')
    if any(type(k) is not str or not 1 <= len(k) <= 80 or type(v) is not str for k,v in variants.items()):
        raise ValueError('Invalid alternative name or source')
    ref = cr.parse(reference, name, literal_loops=literal_loops)
    arity = len(ref[0])
    axes = rr.domain_axes(axes, arity)
    parsed = {k:cr.parse(v, name, literal_loops=literal_loops) for k,v in variants.items()}
    if any(len(p[0]) != arity for p in parsed.values()):
        raise ValueError('Alternative arity mismatch')
    key = lambda args: tuple((type(v),v) for v in args)
    domain = list(itertools.product(*axes))
    indices = {key(args):i for i,args in enumerate(domain)}
    if any(key(c['args']) not in indices for c in suite['cases']):
        raise ValueError('Every suite case must occur in the audit domain')
    if math.prod(map(len, axes)) * sum(cr.statement_bound(p[1]) for p in [ref,*parsed.values()]) > cr.MAX_DOMAIN_STEPS:
        raise ValueError('Combined audit budget exceeded')
    expected = [cr.evaluate(ref,args) for args in domain]
    if any('error' in r for r in expected):
        raise ValueError('Reference fails within the audit domain')
    selected = {indices[key(c['args'])] for c in suite['cases']}
    if any(not rr.matches(expected[indices[key(c['args'])]], {'value':c['expected']}) for c in suite['cases']):
        raise ValueError('Suite expectations disagree with reference')
    rows=[]
    for name_, p in parsed.items():
        mismatch=[]
        for i,args in enumerate(domain):
            got=cr.evaluate(p,args)
            if not rr.matches(got,expected[i]):
                mismatch.append((i,got))
        hit=sum(i in selected for i,_ in mismatch)
        witness=next(((i,v) for i,v in mismatch if i not in selected),None)
        rows.append(dict(name=name_,sha256=rr.sha(variants[name_]),suite_failures=hit,
                         domain_failures=len(mismatch),status=('detected' if hit else 'missed' if mismatch else 'domain_equivalent'),
                         outside_suite_example=None if witness is None else dict(args=list(domain[witness[0]]),expected=expected[witness[0]],actual=witness[1])))
    detectable=sum(r['domain_failures']>0 for r in rows)
    detected=sum(r['status']=='detected' for r in rows)
    return dict(engine='calculation-suite-audit-v1',scope=__doc__,reference_sha256=rr.sha(reference),function=name,
                axes=axes,suite=suite,literal_loops=literal_loops,domain_size=len(domain),
                detectable=detectable,detected=detected,missed=detectable-detected,
                domain_equivalent=len(rows)-detectable,rows=rows,live_edits=0)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['calculation-audit'])
    for name in ('reference','variants','suite','axes'):p.add_argument(name)
    p.add_argument('--literal-loops',action='store_true')
    a=p.parse_args()
    def read(path):return json.loads(rr.load(path),object_pairs_hook=b.unique_pairs)
    print(json.dumps(audit(rr.load(a.reference),read(a.variants),b.load_spec(a.suite),read(a.axes),literal_loops=a.literal_loops),indent=2))

if __name__=='__main__':main()
