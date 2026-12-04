"""Revision-bound maintenance plans. Static evidence only; never executes tests or changes source."""
import argparse
import ast
from collections import deque
import hashlib
import json
from pathlib import Path
import atlas
import self_dossier as sd
import self_review as sr
import settings
import topics

TESTS = (
    'test_acceleration.py','test_atlas.py','test_behavior.py','test_development.py',
    'test_grounded.py','test_hardware_refactor.py','test_intelligence14.py',
    'test_reference_transfer15.py','test_refinement.py','test_runtime.py',
    'test_self_dossier18.py','test_self_review.py','test_speed11.py','test_synthesis16.py',
    'test_synthesis17.py','test_tasks.py','test_topic_ground.py','test_topics.py',
    'test_upgrade.py','test_workflow.py','test_self_plan19.py','test_self_verify20.py','test_repair21.py','test_repair_review22.py','test_arithmetic_lessons23.py','test_lesson_memory24.py','test_candidate_memory25.py','test_self_handoff26.py','test_self_feedback27.py','test_calculation_review28.py','test_calculation_construct29.py','test_calculation_pairs30.py','test_calculation_fallback31.py','test_calculation_loops32.py',
)
HELPERS = ('pair_demo30.py','compare17.py','synthesis_benchmark.py','benchmark.py','retrieval_curriculum.py',
           'retrieval_benchmark.py','strength_benchmark.py')
TITLE = 'Revision-bound maintenance plan v19'
SCOPE = ('Static import-based test selection is a review aid, not coverage measurement or proof of correctness. '
         'Dynamic imports, subprocesses, data files and external dependencies are not fully represented. '
         'Full regression review is required; no tests executed or source modified by this tool.')


def imports(body, known):
    try:
        tree=ast.parse(body)
    except (SyntaxError, ValueError, RecursionError):
        return None
    refs=set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            refs.update(a.name.split('.')[0]+'.py' for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            refs.add(node.module.split('.')[0]+'.py')
    return sorted(refs & set(known))


def impact(graph, target):
    """One deterministic shortest static import path from each importer to target."""
    reverse={name:[] for name in graph}
    for source, targets in graph.items():
        for dest in targets:
            if dest in reverse and dest != source:
                reverse[dest].append(source)
    if target not in reverse:
        raise ValueError('Unknown target module')
    paths={target:[target]}; queue=deque([target])
    while queue:
        node=queue.popleft()
        for source in sorted(reverse[node]):
            if source not in paths:
                paths[source]=[source]+paths[node];queue.append(source)
    return paths


def capture(root, names):
    bodies={};missing={}
    for name in sorted(names):
        body,error=sr.read_module(root,name)
        if error: missing[name]=error
        else: bodies[name]=body
    return bodies,missing


def digest(body):
    return hashlib.sha256(body.encode()).hexdigest()


def live_differences(root, expected, names):
    bodies,missing=capture(root,names)
    actual={name:digest(body) for name,body in bodies.items()}
    return {'changed':sorted(n for n in actual.keys() & expected.keys() if actual[n]!=expected[n]),
            'missing':sorted(expected.keys()-actual.keys()),'appeared':sorted(actual.keys()-expected.keys()),
            'unavailable':missing}


def plan(path, audit_id, target):
    """Archive a plan against a live-checked source audit, with test/helper revisions."""
    if target not in sd.MODULES:
        raise ValueError('Target must be a designated computational module')
    with topics.dbopen(path, True) as db:
        a=sr.get_row(db,audit_id)
        root=Path(a['root'])
        if a['engine']!=sd.ENGINE or set(a['snapshot']['files'])!=set(sd.MODULES):
            raise ValueError('A complete current-scope self-audit is required')
        source={n:sd.archived_body(db,a,n) for n in sd.MODULES}
        expected={n:digest(b) for n,b in source.items()}
        dif=live_differences(root,expected,sd.MODULES)
        if any(dif[k] for k in ('changed','missing','appeared')):
            raise ValueError('Source changed since audit; repeat the full audit')
        tests,missing=capture(root,TESTS+HELPERS)
        bodies={**source,**tests}
        graph={};parse_errors=[]
        for name,body in sorted(bodies.items()):
            refs=imports(body,bodies)
            if refs is None: parse_errors.append(name)
            graph[name]=refs or []
        if target in parse_errors:
            raise ValueError('Target source cannot be parsed')
        paths=impact(graph,target)
        selected=[{'test':n,'path':paths[n],'relation':'direct' if len(paths[n])==2 else 'transitive'}
                  for n in sorted(set(TESTS)&paths.keys())]
        tid=topics.name_id(db,sr.TOPIC)
        evidence={n:{'revision':a['snapshot']['files'][n]['revision'],'sha256':expected[n]} for n in source}
        for name,body in sorted(tests.items()):
            sha=topics.put_blob(db,body)
            row=db.execute('SELECT id FROM revisions WHERE root=? AND path=? AND digest=? ORDER BY id DESC LIMIT 1',(str(root),name,sha)).fetchone()
            rid=row[0] if row else db.execute('INSERT INTO revisions(root,path,digest) VALUES(?,?,?)',(str(root),name,sha)).lastrowid
            db.execute('INSERT OR IGNORE INTO topic_links VALUES(?,?)',(tid,rid))
            evidence[name]={'revision':rid,'sha256':sha}
        report={'schema':1,'audit':audit_id,'root':str(root),'target':target,'scope':SCOPE,
                'source_scope':list(sd.MODULES),'test_scope':list(TESTS),'helper_scope':list(HELPERS),
                'evidence':evidence,'unavailable':missing,'parse_errors':parse_errors,
                'impacted_modules':[{'module':n,'path':paths[n]} for n in sorted(set(sd.MODULES)&paths.keys())],
                'selected_tests':selected,'target_review_hints':[f for f in a['snapshot']['review_candidates'] if f['path']==target],
                'full_regression_required':True,'tests_executed':0}
        sha=topics.put_blob(db,sr.encode(report))
        prior=db.execute('SELECT id FROM knowledge WHERE kind=? AND title=? AND digest=?',('design',TITLE,sha)).fetchone()
        if prior:
            return dict(report,knowledge=prior[0],status='reused')
        kid=db.execute('INSERT INTO knowledge(kind,title,digest) VALUES(?,?,?)',('design',TITLE,sha)).lastrowid
        db.execute('INSERT INTO topic_knowledge VALUES(?,?)',(tid,kid))
        db.executemany('INSERT INTO knowledge_evidence VALUES(?,?)',[(kid,v['revision']) for v in evidence.values()])
        cp=topics.checkpoint_in_transaction(db,tid,f'Maintenance plan for {target}: {len(selected)} statically related test files.',
            'Review candidate changes and run independently reviewed focused and full regression tests before release.')
        return dict(report,knowledge=kid,checkpoint=cp,status='recorded')


def check(path,kid):
    """Verify stored evidence and compare the designated live files; no database writes."""
    with atlas.snapshot(path) as (db,tables):
        row=db.execute('SELECT k.digest,b.body FROM knowledge k JOIN blobs b ON b.digest=k.digest WHERE k.id=? AND k.kind=? AND k.title=?',(kid,'design',TITLE)).fetchone()
        if not row or digest(row[1])!=row[0]: raise ValueError('Unknown or corrupted maintenance plan')
        report=json.loads(row[1]); root=Path(report['root'])
        names=report['source_scope']+report['test_scope']+report['helper_scope']
        if len(names)!=len(set(names)) or any(Path(n).name!=n or n not in set(sd.MODULES+TESTS+HELPERS) for n in names):
            raise ValueError('Invalid maintenance plan scope')
        expected={}
        for name,item in report['evidence'].items():
            if name not in names: raise ValueError('Invalid evidence scope')
            r=db.execute('SELECT r.root,r.path,r.digest,b.body FROM revisions r JOIN blobs b ON b.digest=r.digest WHERE r.id=?',(item['revision'],)).fetchone()
            if not r or tuple(r[:3])!=(str(root),name,item['sha256']) or digest(r[3])!=item['sha256']:
                raise ValueError('Archived maintenance evidence mismatch')
            expected[name]=item['sha256']
        links={r[0] for r in db.execute('SELECT revision FROM knowledge_evidence WHERE knowledge=?',(kid,))}
        if links!={v['revision'] for v in report['evidence'].values()}: raise ValueError('Maintenance evidence links mismatch')
        dif=live_differences(root,expected,names)
        changed=any(dif[k] for k in ('changed','missing','appeared'))
        return {'knowledge':kid,'target':report['target'],'status':'stale' if changed else 'incomplete_scope' if dif['unavailable'] or report['parse_errors'] else 'matches_observed_files',
                **dif,'scope':SCOPE,'full_regression_required':True,'tests_executed':0}



def review_delta(path, kid, after_id):
    """Compare an explicit subsequent audit with a stored plan, not a deployment gate."""
    live=check(path,kid)
    with atlas.snapshot(path) as (db,tables):
        row=db.execute('SELECT b.body FROM knowledge k JOIN blobs b ON b.digest=k.digest WHERE k.id=?',(kid,)).fetchone()
        record=json.loads(row[0]); before=sr.get_row(db,record['audit']); after=sr.get_row(db,after_id)
        if (before['root']!=after['root'] or before['engine']!=after['engine'] or
                set(after['snapshot']['files'])!=set(record['source_scope']) or after_id<=before['id']):
            raise ValueError('Expected a later complete audit of the same root and scope')
        for name in record['source_scope']:
            if record['evidence'][name]['revision']!=before['snapshot']['files'][name]['revision']:
                raise ValueError('Maintenance plan baseline mismatch')
        expected={n:digest(sd.archived_body(db,after,n)) for n in record['source_scope']}
    diff=sd.delta(path,before['id'],after_id)
    changed=[r for r in diff['modules'] if r['status']!='identical_source']
    target=record['target']; extra=[r['path'] for r in changed if r['path']!=target]
    source_live=live_differences(Path(record['root']),expected,record['source_scope'])
    test_scope=set(record['test_scope']+record['helper_scope'])
    test_drift={k:sorted(test_scope & set(live[k])) for k in ('changed','missing','appeared')}
    return {'knowledge':kid,'baseline_audit':before['id'],'candidate_audit':after_id,'target':target,
            'target_changed':any(r['path']==target for r in changed),'other_changed_modules':extra,
            'changes':changed,'candidate_live_differences':source_live,'test_scope_drift':test_drift,
            'incomplete_test_scope':bool(set(live['unavailable']) & test_scope or record['parse_errors']),
            'selected_tests':record['selected_tests'],'full_regression_required':True,
            'tests_executed':0,'scope':SCOPE}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite')
    sub=p.add_subparsers(dest='command',required=True)
    q=sub.add_parser('self-plan');q.add_argument('audit',type=int);q.add_argument('module',choices=sd.MODULES)
    q=sub.add_parser('self-plan-check');q.add_argument('knowledge',type=int)
    q=sub.add_parser('self-plan-review');q.add_argument('knowledge',type=int);q.add_argument('after',type=int)
    args=p.parse_args()
    result=(plan(args.db,args.audit,args.module) if args.command=='self-plan' else
            check(args.db,args.knowledge) if args.command=='self-plan-check' else review_delta(args.db,args.knowledge,args.after))
    print(json.dumps(result,indent=2,ensure_ascii=False))

if __name__=='__main__':main()
