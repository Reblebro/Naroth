"""Read-only retrieval and experimental reference-conditioned native completion."""
import contextlib, argparse, ast, json, re, sys
from functools import lru_cache
from pathlib import Path
import settings, waypoints

def evidence(db, root, query, refresh=True):
    indexed=waypoints.index(db,root) if refresh else None
    return {'index':indexed,'evidence':waypoints.search(db,root,query,8)}

def signature(prompt):
    from reference_transfer import target_function
    f,names=target_function(prompt)
    return f.name,len(names)

REFERENCE_ENGINE='reference-v1:'+sys.implementation.name+':'+'.'.join(map(str,sys.version_info[:3]))

def candidate_reference(db,root,prompt,path=None):
    name,arity=signature(prompt);root=str(Path(root).resolve())
    where="c.root=? AND substr(c.path,-3)='.py'"
    args=[root]
    if path is not None:where+=' AND c.path=?';args.append(path)
    with contextlib.closing(waypoints.connect(db)) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        # Only new canonical bodies require Python parsing. Warm project
        # queries stay in SQL instead of transferring every indexed path.
        missing=conn.execute(f'SELECT DISTINCT r.digest FROM current c JOIN revisions r ON c.revision=r.id WHERE {where} AND NOT EXISTS (SELECT 1 FROM reference_catalog_v10 k WHERE k.digest=r.digest AND k.engine=?) ORDER BY r.digest',(*args,REFERENCE_ENGINE)).fetchall()
        for (digest,) in missing:populate_reference(conn,digest)
        rows=conn.execute(f'SELECT c.path,c.revision,e.line,e.reference FROM current c JOIN revisions r ON c.revision=r.id JOIN reference_entries_v10 e ON e.digest=r.digest WHERE {where} AND e.engine=? AND e.name=? AND e.arity=? ORDER BY c.path,e.line LIMIT 2',(*args,REFERENCE_ENGINE,name,arity)).fetchall()
        if len(rows)!=1:return None,'no matching reference' if not rows else 'ambiguous reference; specify a unique source path'
        return dict(zip(('path','revision','line','reference'),rows[0])),None

@lru_cache(maxsize=64)
def reference_catalog(body):
    """Cache immutable analysis of source content; provenance stays with each revision."""
    try:tree=ast.parse(body)
    except (SyntaxError,ValueError,RecursionError):return ()
    found=[]
    for f in tree.body:
        if not isinstance(f,ast.FunctionDef) or f.decorator_list:continue
        args=f.args
        if args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg or args.defaults:continue
        if len(f.body)!=1 or not isinstance(f.body[0],ast.Return) or f.body[0].value is None:continue
        try:expression=ast.unparse(f.body[0].value)
        except (ValueError,RecursionError):continue
        ref=f'def {f.name}({", ".join(a.arg for a in args.args)}): return {expression}'
        found.append((f.name,len(args.args),f.lineno,ref))
    return tuple(found)

def populate_reference(conn,digest):
    key=(digest,REFERENCE_ENGINE)
    body=conn.execute('SELECT body FROM blobs WHERE digest=?',(digest,)).fetchone()[0]
    entries=reference_catalog(body)
    conn.execute('INSERT INTO reference_catalog_v10 VALUES(?,?)',key)
    conn.executemany('INSERT INTO reference_entries_v10 VALUES(?,?,?,?,?,?)',((*key,*row) for row in entries))

def choose_indexed_reference(conn,rows,prompt,path=None):
    """Persist derived reference entries once per content digest and parser version.
    Caller owns the transaction; every returned path/revision comes from its own allowed rows.
    """
    name,arity=signature(prompt)
    eligible=[(rel,rid,digest) for rel,rid,digest in rows if rel.endswith('.py') and (path is None or rel==path)]
    digests=list(dict.fromkeys(digest for _,_,digest in eligible))
    matches={}
    # Bound SQL parameters for compatibility with older SQLite builds. The
    # input order, per-path ambiguity and provenance are retained below.
    for start in range(0,len(digests),400):
        group=digests[start:start+400];marks=','.join('?' for _ in group)
        existing={r[0] for r in conn.execute(f'SELECT digest FROM reference_catalog_v10 WHERE engine=? AND digest IN ({marks})',(REFERENCE_ENGINE,*group))}
        for digest in group:
            if digest in existing:continue
            populate_reference(conn,digest)
        for digest,line,ref in conn.execute(f'SELECT digest,line,reference FROM reference_entries_v10 WHERE engine=? AND name=? AND arity=? AND digest IN ({marks}) ORDER BY digest,line',(REFERENCE_ENGINE,name,arity,*group)):
            matches.setdefault(digest,[]).append((line,ref))
    found=[]
    for rel,rid,digest in eligible:
        for line,ref in matches.get(digest,()):
            found.append(dict(path=rel,revision=rid,line=line,reference=ref))
    if len(found)!=1:return None,'no matching reference' if not found else 'ambiguous reference; specify a unique source path'
    return found[0],None

def choose_reference(rows,prompt,path=None):
    name,arity=signature(prompt);found=[]
    for rel,rid,body in rows:
        if not rel.endswith('.py') or (path is not None and rel!=path):continue
        for n,a,line,ref in reference_catalog(body):
            if n==name and a==arity:found.append(dict(path=rel,revision=rid,line=line,reference=ref))
    if len(found)!=1:return None, 'no matching reference' if not found else 'ambiguous reference; specify a unique source path'
    return found[0],None

def complete(model, db, root, prompt, path=None, refresh=True, tokens=48):
    if not 1<=tokens<=80:raise ValueError('tokens must be 1–80')
    if refresh:waypoints.index(db,root)
    ref,reason=candidate_reference(db,root,prompt,path)
    return complete_reference(model,prompt,ref,reason,tokens)

def complete_reference(model,prompt,ref,reason,tokens=48):
    if not 1<=tokens<=80:raise ValueError('tokens must be 1–80')
    if ref is None:return dict(status='no_reference',reason=reason,completion=None)
    full=ref['reference']+'\n'+prompt
    size=len(full.encode('utf-8'))+1
    if size+tokens>model.config['context']:
        return dict(status='context_limit',reason='Reference plus requested output does not fit the neural context',evidence=ref,completion=None)
    raw=model.generate(full,tokens);lines=raw.splitlines();output=lines[0].strip() if lines else ''
    try:ast.parse(output,mode='eval');valid=True
    except SyntaxError:valid=False
    return dict(status='experimental_suggestion',completion=output,syntax_valid=valid,evidence=ref,context_bytes=size,verified=False)

def main():
    p=argparse.ArgumentParser();p.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite');sp=p.add_subparsers(dest='cmd',required=True)
    g=sp.add_parser('ground');g.add_argument('root');g.add_argument('query');g.add_argument('--no-refresh',action='store_true')
    c=sp.add_parser('complete-project');c.add_argument('root');c.add_argument('prompt');c.add_argument('--path');c.add_argument('--tokens',type=int,default=48);c.add_argument('--no-refresh',action='store_true');c.add_argument('--model',type=Path,default=settings.HOME/'development-v49'/'best.pt')
    a=p.parse_args()
    if a.cmd=='ground':r=evidence(a.db,a.root,a.query,not a.no_refresh)
    else:
        from runtime_profile import load_for_inference
        m,_=load_for_inference(a.model);r=complete(m,a.db,a.root,a.prompt,a.path,not a.no_refresh,a.tokens)
    print(json.dumps(r,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
