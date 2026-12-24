"""Static test-case review map over archived maintenance evidence; never executes code."""
import argparse
import ast
from collections import defaultdict, deque
import json
from pathlib import Path
import atlas
import self_dossier as sd
import self_plan as sp
import settings

SCOPE = ('Syntactic call hints from archived source, not runtime coverage, test results, '
         'or a regression-test exclusion rule. Aliases may be rebound; dynamic calls, '
         'fixtures, inheritance, nested functions and cross-file helper calls are not resolved. '
         'Review all related tests and full regression evidence independently.')
DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)


def nodes(body):
    """Walk a lexical body without descending into nested definitions or lambdas."""
    stack = list(reversed(body))
    while stack:
        node = stack.pop()
        if isinstance(node, DEFS + (ast.ClassDef, ast.Lambda)):
            continue
        yield node
        stack.extend(reversed(list(ast.iter_child_nodes(node))))


def bindings(items, module):
    modules, names = set(), defaultdict(set)
    for node in items:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == module:
                    modules.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module == module:
            for alias in node.names:
                if alias.name != '*':
                    names[alias.asname or alias.name].add(alias.name)
    return modules, names


def test_map(body, module, symbols):
    """Return named test definitions, including one shortest local helper path per symbol."""
    tree = ast.parse(body)
    definitions = defaultdict(list)
    for node in tree.body:
        if isinstance(node, DEFS):
            definitions[node.name].append((node, None))
        elif isinstance(node, ast.ClassDef):
            for method in node.body:
                if isinstance(method, DEFS):
                    definitions[node.name + '.' + method.name].append((method, node.name))
    duplicates = sorted(k for k,v in definitions.items() if len(v) != 1)
    global_modules, global_names = bindings(tree.body, module)
    refs, edges, lines = {}, {}, {}
    for key, values in sorted(definitions.items()):
        if len(values) != 1:
            continue
        node, owner = values[0]
        local = list(nodes(node.body))
        local_modules, local_names = bindings(local, module)
        mods = global_modules | local_modules
        named = {k: global_names.get(k,set()) | local_names.get(k,set()) for k in global_names.keys() | local_names.keys()}
        refs[key] = defaultdict(set); edges[key] = set(); lines[key] = node.lineno
        for call in (n for n in local if isinstance(n, ast.Call)):
            f = call.func
            if isinstance(f, ast.Name):
                for symbol in named.get(f.id, set()) & symbols:
                    refs[key][symbol].add(call.lineno)
                if f.id in definitions and len(definitions[f.id]) == 1:
                    edges[key].add(f.id)
            elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
                if f.value.id in mods and f.attr in symbols:
                    refs[key][f.attr].add(call.lineno)
                if owner and f.value.id in ('self','cls'):
                    target = owner + '.' + f.attr
                    if target in definitions and len(definitions[target]) == 1:
                        edges[key].add(target)
    cases = []
    for key in sorted(lines):
        if not key.split('.')[-1].startswith('test_'):
            continue
        matches = {}; queue = deque([(key,[key])]); seen = {key}
        while queue:
            current,path = queue.popleft()
            for symbol,loc in sorted(refs[current].items()):
                if symbol not in matches:
                    matches[symbol] = {'symbol':symbol,'helper_path':path,'call_lines':sorted(loc),
                                       'relation':'direct' if len(path)==1 else 'local_helper'}
            for dest in sorted(edges[current]-seen):
                seen.add(dest); queue.append((dest,path+[dest]))
        cases.append({'test':key,'line':lines[key],'matches':list(matches.values())})
    return cases, duplicates


def load_plan(db, kid):
    row = db.execute('SELECT k.digest,b.body FROM knowledge k JOIN blobs b ON b.digest=k.digest WHERE k.id=? AND k.kind=? AND k.title=?',(kid,'design',sp.TITLE)).fetchone()
    if not row or sp.digest(row[1]) != row[0]:
        raise ValueError('Unknown or corrupted maintenance plan')
    plan = json.loads(row[1]); bodies = {}
    if type(plan) is not dict:
        raise ValueError('Invalid plan scope')
    try:
        source, tests, helpers = plan['source_scope'], plan['test_scope'], plan['helper_scope']
    except (KeyError, TypeError):
        raise ValueError('Invalid plan scope')
    try:
        allowed_scope = (type(source) is list and type(tests) is list and type(helpers) is list
                         and plan.get('target') in sd.MODULES
                         and set(source) <= set(sd.MODULES) and set(tests) <= set(sp.TESTS)
                         and set(helpers) <= set(sp.HELPERS))
    except TypeError:
        allowed_scope = False
    if not allowed_scope:
        raise ValueError('Invalid plan scope')
    names = source + tests + helpers
    if len(names) != len(set(names)) or any(type(n) is not str or Path(n).name != n for n in names):
        raise ValueError('Invalid plan scope')
    allowed = set(names)
    fixed = set(sd.MODULES + sp.TESTS + sp.HELPERS)
    if (type(plan.get('unavailable', {})) is not dict or not set(plan.get('unavailable', {})) <= fixed
            or type(plan.get('parse_errors', [])) is not list or not set(plan.get('parse_errors', [])) <= fixed):
        raise ValueError('Invalid plan scope')
    for key, test_names in (('selected_tests', set(sp.TESTS)), ('impacted_modules', set(sd.MODULES))):
        entries = plan.get(key, [])
        if type(entries) is not list:
            raise ValueError('Invalid plan scope')
        for entry in entries:
            if (type(entry) is not dict or entry.get('test' if key == 'selected_tests' else 'module') not in test_names
                    or type(entry.get('path')) is not list or any(p not in fixed for p in entry['path'])):
                raise ValueError('Invalid plan scope')
    if type(plan.get('evidence')) is not dict:
        raise ValueError('Invalid plan scope')
    for name, evidence in plan['evidence'].items():
        if name not in names:
            raise ValueError('Invalid evidence scope')
        row = db.execute('SELECT r.root,r.path,r.digest,b.body FROM revisions r JOIN blobs b ON b.digest=r.digest WHERE r.id=?',(evidence['revision'],)).fetchone()
        if not row or tuple(row[:3]) != (plan['root'],name,evidence['sha256']) or sp.digest(row[3]) != evidence['sha256']:
            raise ValueError('Archived maintenance evidence mismatch')
        bodies[name] = row[3]
    links = {r[0] for r in db.execute('SELECT revision FROM knowledge_evidence WHERE knowledge=?',(kid,))}
    if links != {v['revision'] for v in plan['evidence'].values()}:
        raise ValueError('Maintenance evidence links mismatch')
    return plan,bodies


def report(path,kid,symbol=None):
    with atlas.snapshot(path) as (db,_):
        plan,bodies = load_plan(db,kid)
    target=plan['target']; tree=ast.parse(bodies[target]); defs=defaultdict(list)
    for node in tree.body:
        if isinstance(node, DEFS):
            defs[node.name].append(node.lineno)
    symbols={n for n,v in defs.items() if len(v)==1}
    if symbol is not None and symbol not in symbols:
        raise ValueError('Expected a unique top-level function in the archived target')
    if symbol is not None:
        symbols={symbol}
    selected={r['test'] for r in plan['selected_tests']}
    cases=[]; unavailable=dict(plan['unavailable']); ambiguous={}
    for name in sorted(plan['test_scope']):
        if name not in bodies:
            continue
        try:
            found,duplicates=test_map(bodies[name],Path(target).stem,symbols)
        except (SyntaxError, ValueError, RecursionError):
            unavailable[name]='parse failed'; continue
        if duplicates: ambiguous[name]=duplicates
        for case in found:
            cases.append(dict(case,file=name,revision=plan['evidence'][name]['revision'],in_file_review_set=name in selected))
    matched=[c for c in cases if c['matches']]
    matched.sort(key=lambda c:(not any(m['relation']=='direct' for m in c['matches']),c['file'],c['line']))
    counts={s:sum(any(m['symbol']==s for m in c['matches']) for c in cases) for s in sorted(symbols)}
    return {'plan':kid,'target':target,'target_revision':plan['evidence'][target]['revision'],
            'symbol':symbol,'symbols':counts,'ambiguous_target_functions':sorted(k for k,v in defs.items() if len(v)!=1),
            'archived_test_cases':len(cases),'file_review_cases':sum(c['in_file_review_set'] for c in cases),
            'matched_cases':matched,'unmatched_review_cases':[c for c in cases if c['in_file_review_set'] and not c['matches']],
            'unavailable':unavailable,'ambiguous_test_definitions':ambiguous,'scope':SCOPE,
            'archive_only':True,'full_regression_required':True,'tests_executed':0}


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite')
    p.add_argument('command',choices=['self-verify']);p.add_argument('plan',type=int);p.add_argument('--symbol')
    a=p.parse_args();print(json.dumps(report(a.db,a.plan,a.symbol),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
