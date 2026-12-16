"""Compose validated, non-overlapping Python repairs into revision-bound patch bundles.
No live source writes or project execution. Explicit file scope and test cases required.
"""
import argparse
import ast
import difflib
import hashlib
import json
from pathlib import Path
import re
import symtable
import project_structure as inventory
import project_triage70 as triage
from code_gate69 import FUN, verify

MAX_EDITS=64
SCOPE='Review-only bundle. Finite standalone function checks, not project runtime tests or proof of correctness.'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def function(tree,name):
    found=[n for n in tree.body if type(n) is ast.FunctionDef and n.name==name]
    if len(found)!=1: raise ValueError('ambiguous function')
    return found[0]

def patched(data, edits):
    if not 1<=len(edits)<=MAX_EDITS: raise ValueError('edit budget')
    out=data
    boundary=len(data)
    for e in sorted(edits,key=lambda e:e['start'],reverse=True):
        start,end=e['start'],e['end']
        if type(start) is not int or type(end) is not int or not 0<=start<end<=boundary:
            raise ValueError('overlapping or invalid edits')
        if not all(isinstance(e[k],str) and e[k].isidentifier() for k in ('old','new')):
            raise ValueError('invalid identifier edit')
        if data[start:end]!=e['old'].encode('utf-8'):
            raise ValueError('stale edit')
        out=out[:start]+e['new'].encode('utf-8')+out[end:]
        boundary=start
    return out

def scoped_paths(root, paths):
    root=Path(root).resolve(strict=True)
    if not root.is_dir() or not 1<=len(paths)<=inventory.MAX_FILES: raise ValueError('invalid project scope')
    selected={}
    for p in paths:
        p=Path(p)
        if p.is_absolute() or any(x in ('..','.') for x in p.parts) or not re.fullmatch(r'[A-Za-z0-9_./-]+\.py',p.as_posix()):
            raise ValueError('expected safe relative Python path')
        walk=root
        for part in p.parts:
            walk=walk/part
            if walk.is_symlink(): raise ValueError('symlink in project scope')
        if not walk.resolve(strict=True).is_relative_to(root): raise ValueError('path outside root')
        if p.name in selected: raise ValueError('duplicate basename')
        selected[p.name]=(p.as_posix(),walk)
    return selected

def diff_for(path,before,after):
    # difflib omits the conventional marker for missing final newlines.
    # Add it explicitly so git apply can consume either form.
    lines=difflib.unified_diff(before.decode('utf-8').splitlines(True),after.decode('utf-8').splitlines(True),fromfile='a/'+path,tofile='b/'+path)
    return ''.join(line if line.endswith('\n') else line+'\n\\ No newline at end of file\n' for line in lines)

def apply_patch(sources,patch):
    """Reconstruct candidate bytes for each file diff in a generated patch."""
    if patch=='': return {}
    data=patch.encode('utf-8')
    if not data.endswith(b'\n'): raise ValueError('unterminated patch')
    hunk=re.compile(rb'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@\n$')
    lines=data.splitlines(keepends=True); result={}; i=0
    while i<len(lines):
        header=lines[i]
        if not header.startswith(b'--- a/') or not header.endswith(b'\n'): raise ValueError('invalid patch header')
        rel_bytes=header[6:-1]; rel=rel_bytes.decode('utf-8')
        if rel not in sources or rel in result: raise ValueError('patch target mismatch')
        i+=1
        if i>=len(lines) or lines[i]!=b'+++ b/'+rel_bytes+b'\n': raise ValueError('invalid patch header')
        i+=1
        src=sources[rel].splitlines(keepends=True); out=[]; cursor=0; hunks=0
        while i<len(lines) and lines[i].startswith(b'@@ '):
            match=hunk.fullmatch(lines[i])
            if not match: raise ValueError('invalid hunk header')
            old_start=int(match.group(1)); old_count=int(match.group(2)) if match.group(2) is not None else 1
            new_start=int(match.group(3)); new_count=int(match.group(4)) if match.group(4) is not None else 1
            i+=1; hunks+=1
            target=old_start-1 if old_count else old_start
            if target<cursor or target>len(src): raise ValueError('invalid hunk position')
            out.extend(src[cursor:target]); cursor=target
            expected_new=new_start-1 if new_count else new_start
            if expected_new!=len(out): raise ValueError('invalid new hunk position')
            old_seen=new_seen=0
            while old_seen<old_count or new_seen<new_count:
                if i>=len(lines): raise ValueError('truncated hunk')
                line=lines[i]; i+=1
                if not line.endswith(b'\n'): raise ValueError('invalid patch line')
                no_newline=False
                if i<len(lines) and lines[i]==b'\\ No newline at end of file\n': no_newline=True; i+=1
                tag=line[:1]; content=line[1:]
                if no_newline:
                    if not content.endswith(b'\n'): raise ValueError('invalid newline marker')
                    content=content[:-1]
                if tag==b' ':
                    if cursor>=len(src) or src[cursor]!=content: raise ValueError('patch context mismatch')
                    out.append(content); cursor+=1; old_seen+=1; new_seen+=1
                elif tag==b'-':
                    if cursor>=len(src) or src[cursor]!=content: raise ValueError('patch removal mismatch')
                    cursor+=1; old_seen+=1
                elif tag==b'+':
                    out.append(content); new_seen+=1
                else: raise ValueError('invalid patch line')
            if old_seen!=old_count or new_seen!=new_count: raise ValueError('invalid hunk count')
        if not hunks: raise ValueError('missing patch hunk')
        result[rel]=b''.join(out)+b''.join(src[cursor:])
    return result

def context_ok(data,fn):
    # Do not certify a builtin call if a module binding could change its meaning.
    table=symtable.symtable(data.decode('utf-8'),'<source>','exec')
    builtin_calls={n.func.id for n in ast.walk(fn) if type(n) is ast.Call and type(n.func) is ast.Name and n.func.id in FUN}
    for name in builtin_calls:
        try: s=table.lookup(name)
        except KeyError: continue
        if s.is_assigned() or s.is_imported() or s.is_namespace(): return False
    if any(type(n) is ast.ImportFrom and any(a.name=='*' for a in n.names) for n in ast.walk(ast.parse(data))): return False
    return True

def plan(root, paths, specs):
    chosen=scoped_paths(root,paths)
    source={n:inventory.read_source(p) for n,(_,p) in chosen.items()}
    report=triage.report([p for _,p in chosen.values()],specs)
    if any(sha(source[r['file']])!=r['sha256'] for r in report['files']):
        raise ValueError('source changed during analysis')
    groups={}
    skipped=[]
    for p in report['proposals']:
        n=p['file']
        if p['status']!='validated_proposal':
            skipped.append({'file':chosen[n][0],'function':p['function'],'reason':p['status']})
            continue
        if not context_ok(source[n],function(triage.parse(source[n],n),p['function'])):
            skipped.append({'file':chosen[n][0],'function':p['function'],'reason':'module binding ambiguity'})
            continue
        groups.setdefault(n,[]).append(p)
    if sum(map(len,groups.values()))>MAX_EDITS: raise ValueError('edit budget')
    files=[]; diffs=[]
    for n,proposals in sorted(groups.items()):
        rel,_=chosen[n]
        original=source[n]
        for p in proposals:
            if p['base_sha256']!=sha(original) or sha(patched(original,[p['edit']]))!=p['candidate_sha256']:
                raise ValueError('proposal fingerprint mismatch')
        updated=patched(original,[p['edit'] for p in proposals])
        tree=triage.parse(updated,n)
        evidence=[]
        for p in proposals:
            f=function(tree,p['function'])
            params=triage.parameters(f)
            cases=triage.validate_spec(specs[n+':'+p['function']])
            if not all(verify(ast.unparse(f),f.name,params,v) for v in cases.values()):
                raise ValueError('combined repair failed verification')
            evidence.append({'function':f.name,'search_cases':len(cases['search']),'validation_cases':len(cases['validation'])})
        diffs.append(diff_for(rel,original,updated))
        files.append({'path':rel,'base_sha256':sha(original),'candidate_sha256':sha(updated),'edits':len(proposals),'evidence':evidence,'affected_files':sorted({chosen[a][0] for p in proposals for a in p['affected_files']})})
    # Include every selected file, not merely edited ones, in the revision preflight.
    revisions={rel:sha(source[n]) for n,(rel,_) in sorted(chosen.items())}
    patch=''.join(diffs)
    result={'format':'seth-patch-bundle-v1','scope':SCOPE,'revisions':revisions,'files':files,'skipped':skipped,'patch':patch,'patch_sha256':sha(patch.encode('utf-8')),'live_edits':0,'project_tests_executed':0}
    if not current(root,result): raise ValueError('source changed during plan')
    return result

def current(root,bundle):
    """Check selected files, patch contents and base/candidate fingerprints; not an authorization or signature."""
    if type(bundle) is not dict or bundle.get('format')!='seth-patch-bundle-v1': return False
    try:
        if sha(bundle['patch'].encode('utf-8'))!=bundle['patch_sha256']: return False
        revisions=bundle['revisions']; files=bundle['files']
        if type(revisions) is not dict or type(files) is not list: return False
        chosen=scoped_paths(root,list(revisions)); sources={}
        for rel,path in chosen.values():
            if type(revisions[rel]) is not str: return False
            raw=inventory.read_source(path)
            if sha(raw)!=revisions[rel]: return False
            sources[rel]=raw
        expected={}
        for entry in files:
            if type(entry) is not dict: return False
            rel=entry['path']; base=entry['base_sha256']; candidate=entry['candidate_sha256']
            if type(rel) is not str or type(base) is not str or type(candidate) is not str: return False
            if rel in expected or rel not in sources or base!=revisions[rel]: return False
            expected[rel]=candidate
        produced=apply_patch(sources,bundle['patch'])
        if set(produced)!=set(expected): return False
        return all(sha(data)==expected[rel] for rel,data in produced.items())
    except (OSError,ValueError,KeyError,TypeError,AttributeError): return False

def main():
    p=argparse.ArgumentParser(description=__doc__)
    subs=p.add_subparsers(dest='command',required=True)
    a=subs.add_parser('plan');a.add_argument('root');a.add_argument('spec');a.add_argument('files',nargs='+')
    b=subs.add_parser('check');b.add_argument('root');b.add_argument('bundle')
    args=p.parse_args()
    def load(path,limit):
        with open(path,'rb') as f: raw=f.read(limit+1)
        if len(raw)>limit: raise ValueError('JSON size limit')
        return json.loads(raw)
    if args.command=='plan':
        print(json.dumps(plan(args.root,args.files,load(args.spec,65536)),indent=2))
        return 0
    ok=current(args.root,load(args.bundle,2*1024*1024))
    print(json.dumps({'current':ok,'scope':'fingerprint check only'}))
    return 0 if ok else 1
if __name__=='__main__': raise SystemExit(main())
