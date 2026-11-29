"""Developer-supervised maintenance reports over archived source snapshots.
Only full audit writes knowledge; reports never execute, modify or deploy code.
"""
import argparse
import ast
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
import atlas
import self_review as sr
import settings

CATEGORIES = {
    'Neural runtime': ('native.py','fast_decode.py','batch_decode.py','balanced.py','adaptive.py','intelligence.py','focus.py','develop.py'),
    'Reasoning and evaluation': ('grounded.py','reference_transfer.py','synthesis.py','behavior.py','topic_ground.py','calculation_review.py','calculation_construct.py'),
    'Knowledge and evidence': ('waypoints.py','topics.py','task_memory.py','atlas.py','wiki.py'),
    'Development workflow': ('workflow.py','development.py','self_review.py','self_dossier.py','self_plan.py','self_verify.py','repair.py','repair_review.py','arithmetic_lessons.py','lesson_memory.py','self_handoff.py','self_feedback.py'),
    'Hardware and configuration': ('runtime_profile.py','hardware.py','settings.py'),
}
MODULES = tuple(name for names in CATEGORIES.values() for name in names)
ENGINE = sr.ENGINE + ':full-v30:' + hashlib.sha256('\n'.join(MODULES).encode()).hexdigest()[:12]
SCOPE = ('Static archived-source inspection only. Imports indicate possible dependencies, not runtime calls. '
         'Review hints are not confirmed defects; AST matches are not proof of equivalent behavior. '
         'No code execution, edits, deployment, or permission changes.')


def full_audit(path, root=sr.ROOT):
    return sr.audit(path, root, modules=MODULES, engine=ENGINE)


def archived_body(db, audit, module):
    entry = audit['snapshot']['files'][module]
    row = db.execute('SELECT r.root,r.path,r.digest,b.body FROM revisions r JOIN blobs b ON b.digest=r.digest WHERE r.id=?', (entry['revision'],)).fetchone()
    if row is None or tuple(row[:3]) != (audit['root'], module, entry['sha256']):
        raise ValueError('Archived revision does not match the audit')
    if hashlib.sha256(row[3].encode()).hexdigest() != entry['sha256']:
        raise ValueError('Archived source digest mismatch')
    return row[3]


def structure(body):
    try:
        tree = ast.parse(body)
    except (SyntaxError, ValueError, RecursionError):
        return None
    functions = defaultdict(list)
    imports = set()
    def walk(node, prefix=''):
        if isinstance(node, (ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            name = prefix + node.name
            if not isinstance(node, ast.ClassDef):
                # Includes decorators, defaults and nested definitions; position-independent.
                digest = hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest()
                functions[name].append({'line':node.lineno,'ast_sha256':digest})
            prefix = name + '.'
        if isinstance(node, ast.Import):
            imports.update(a.name.split('.')[0]+'.py' for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            imports.add(node.module.split('.')[0]+'.py')
        for child in ast.iter_child_nodes(node):
            walk(child,prefix)
    walk(tree)
    return {'functions':dict(functions), 'imports':sorted(imports & set(MODULES)),
            'module_ast':hashlib.sha256(ast.dump(tree,include_attributes=False).encode()).hexdigest()}


def dossier(path, audit_id):
    with atlas.snapshot(path) as (db,tables):
        if 'self_audits_v12' not in tables:
            raise ValueError('No self-audit recorded')
        a = sr.get_row(db,audit_id)
        files = a['snapshot']['files']
        # Reviews from any earlier audit of the same root only. A review of an exact
        # revision and line remains applicable even when the source is re-audited.
        reviews = {}
        if 'self_reviews_v12' in tables:
            for row in db.execute('''SELECT r.id,r.revision,r.line,r.decision,r.knowledge FROM self_reviews_v12 r
              JOIN self_audits_v12 s ON s.id=r.audit WHERE s.root=? AND s.id<=? ORDER BY r.id''',(a['root'],audit_id)):
                reviews[(row['revision'],row['line'])] = dict(row)
        edges = []
        modules = []
        for name,entry in sorted(files.items()):
            detail = structure(archived_body(db,a,name))
            if detail:
                edges.extend({'source':name,'target':t,'target_in_snapshot':t in files} for t in detail['imports'] if t!=name)
            modules.append({'path':name,'revision':entry['revision'],'parse_ok':detail is not None,
                'functions':len(entry['analysis']['functions'])})
        incoming = Counter(e['target'] for e in edges if e['target_in_snapshot'])
        items=[]
        for f in a['snapshot']['review_candidates']:
            review=reviews.get((f['revision'],f['line']))
            items.append(dict(f,review=review,review_status=review['decision'] if review else 'unreviewed',
                              direct_importers=incoming[f['path']]))
        groups=[]
        for label,names in CATEGORIES.items():
            present=[m for m in modules if m['path'] in names]
            candidates=[f for f in items if f['path'] in names]
            groups.append({'category':label,'expected_modules':len(names),'archived_modules':len(present),
                           'parsed_modules':sum(m['parse_ok'] for m in present),'functions':sum(m['functions'] for m in present),
                           'review_hints':len(candidates),'unreviewed':sum(f['review_status']=='unreviewed' for f in candidates)})
        return {'audit':audit_id,'root':a['root'],'engine':a['engine'],'checkpoint':a['checkpoint'],
                'categories':groups,'modules':modules,'unavailable':a['snapshot']['unavailable'],
                'dependencies':edges,'review_hints':items,'scope':SCOPE}


def delta(path, before, after):
    with atlas.snapshot(path) as (db,tables):
        if 'self_audits_v12' not in tables: raise ValueError('No self-audit recorded')
        a,b=sr.get_row(db,before),sr.get_row(db,after)
        x,y=a['snapshot']['files'],b['snapshot']['files']
        results=[]
        for name in sorted(x.keys() & y.keys()):
            if x[name]['sha256']==y[name]['sha256']:
                results.append({'path':name,'status':'identical_source','before_revision':x[name]['revision'],'after_revision':y[name]['revision']})
                continue
            old,new=structure(archived_body(db,a,name)),structure(archived_body(db,b,name))
            row={'path':name,'before_revision':x[name]['revision'],'after_revision':y[name]['revision']}
            if old is None or new is None:
                results.append(dict(row,status='uncomparable_parse_error'));continue
            u,v=old['functions'],new['functions']
            changes=[]
            for fn in sorted(u.keys()|v.keys()):
                left,right=u.get(fn,[]),v.get(fn,[])
                if len(left)>1 or len(right)>1: state='ambiguous_name'
                elif not left:state='added'
                elif not right:state='removed'
                elif left[0]['ast_sha256']==right[0]['ast_sha256']:state='unchanged_ast'
                else:state='changed_ast'
                changes.append({'function':fn,'status':state,'before':left,'after':right})
            results.append(dict(row,status='same_module_ast' if old['module_ast']==new['module_ast'] else 'changed_module_ast',functions=changes,
                                imports_added=sorted(set(new['imports'])-set(old['imports'])),imports_removed=sorted(set(old['imports'])-set(new['imports']))))
        return {'before':before,'after':after,'same_root':a['root']==b['root'],'same_audit_engine':a['engine']==b['engine'],
                'only_before':sorted(x.keys()-y.keys()),'only_after':sorted(y.keys()-x.keys()),'modules':results,'scope':SCOPE}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite')
    sub=p.add_subparsers(dest='command',required=True);sub.add_parser('self-audit-full')
    q=sub.add_parser('self-dossier');q.add_argument('audit',type=int)
    q=sub.add_parser('self-delta');q.add_argument('before',type=int);q.add_argument('after',type=int)
    a=p.parse_args()
    result=full_audit(a.db) if a.command=='self-audit-full' else dossier(a.db,a.audit) if a.command=='self-dossier' else delta(a.db,a.before,a.after)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
