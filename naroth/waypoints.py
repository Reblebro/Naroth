"""Read-only source indexing, content-addressed history, and explicit retrieval."""
import argparse, contextlib, contextvars, hashlib, json, os, re, sqlite3, stat
from pathlib import Path
import settings

READONLY=contextvars.ContextVar('waypoints_readonly',default=False)

@contextlib.contextmanager
def readonly():
    token=READONLY.set(True)
    try:yield
    finally:READONLY.reset(token)
EXT={'.py','.rs','.c','.h','.cpp','.hpp','.toml','.md','.txt','.json','.sh','.go','.js','.ts','.java','.kt','.kts','.gradle','.xml','.cmake','.ps1'}
EXACT={'Makefile','GNUmakefile','Dockerfile','CMakeLists.txt'}
SKIP={'.git','target','build','node_modules','.venv','venv','__pycache__','dist'}

def connect(path):
    path=Path(path)
    if path.is_symlink():raise ValueError('unexpected symlink database')
    if READONLY.get():
        info=path.stat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077):
            raise ValueError('database must be owner-only')
        uri=path.resolve(strict=True).as_uri()+'?mode=ro'
        db=sqlite3.connect(uri,uri=True,timeout=30)
        db.execute('PRAGMA query_only=ON');db.execute('PRAGMA foreign_keys=ON')
        return db
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    if path.exists():
        info=path.stat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077):
            raise ValueError('database must be owner-only')
    else:
        fd=os.open(path,os.O_RDWR|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600);os.close(fd)
    db=sqlite3.connect(path,timeout=30);os.chmod(path,0o600);db.execute('PRAGMA foreign_keys=ON');db.execute('PRAGMA journal_mode=WAL');db.executescript('''
    CREATE TABLE IF NOT EXISTS blobs (digest TEXT PRIMARY KEY, body TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS revisions (id INTEGER PRIMARY KEY, root TEXT NOT NULL, path TEXT NOT NULL, digest TEXT REFERENCES blobs(digest), observed TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS current (root TEXT NOT NULL, path TEXT NOT NULL, revision INTEGER NOT NULL REFERENCES revisions(id), PRIMARY KEY(root,path));
    CREATE INDEX IF NOT EXISTS rev_path ON revisions(root,path,id);
    CREATE TABLE IF NOT EXISTS reference_catalog_v10(digest TEXT NOT NULL REFERENCES blobs(digest),engine TEXT NOT NULL,PRIMARY KEY(digest,engine));
    CREATE TABLE IF NOT EXISTS reference_entries_v10(digest TEXT NOT NULL,engine TEXT NOT NULL,name TEXT NOT NULL,arity INTEGER NOT NULL,line INTEGER NOT NULL,reference TEXT NOT NULL,PRIMARY KEY(digest,engine,name,arity,line),FOREIGN KEY(digest,engine) REFERENCES reference_catalog_v10(digest,engine));
    CREATE INDEX IF NOT EXISTS reference_lookup_v11 ON reference_entries_v10(engine,name,arity,digest,line);
    CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(root UNINDEXED,path,body,revision UNINDEXED, start_line UNINDEXED);
    ''');return db

def index(dbpath,root):
    with contextlib.closing(connect(dbpath)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        return index_in_transaction(db,root)

def delete_chunks(db,root,path):
    # FTS path phrase narrows deletion to matching postings. Exact SQL filters
    # enforce ownership and filename equality. Non-ASCII or tokenless paths
    # use the original exhaustive deletion to avoid tokenizer differences.
    if path.isascii() and re.search(r'[a-zA-Z0-9]',path):
        phrase='path : "'+path.replace('"','""')+'"'
        db.execute('DELETE FROM search WHERE search MATCH ? AND root=? AND path=?',(phrase,root,path))
    else:
        db.execute('DELETE FROM search WHERE root=? AND path=?',(root,path))

def index_in_transaction(db,root):
    """Scan inside an existing write transaction; caller commits or rolls back."""
    root=Path(root).resolve(strict=True)
    if not root.is_dir():raise ValueError('Project must be a directory')
    key=str(root);changed=0;seen=set();skipped=0;unavailable=[]
    old=dict(db.execute('SELECT c.path,r.digest FROM current c JOIN revisions r ON c.revision=r.id WHERE c.root=?',(key,)))
    def files():
        def fail(error):raise error
        for folder,dirs,names in os.walk(root,followlinks=False,onerror=fail):
            dirs[:]=sorted(x for x in dirs if x not in SKIP and not x.startswith('.') and not (Path(folder)/x).is_symlink())
            for name in sorted(names):
                if not name.startswith('.'):
                    yield Path(folder)/name
    for p in files():
        rel=p.relative_to(root)
        if p.is_symlink() or not p.is_file() or (p.suffix.lower() not in EXT and p.name not in EXACT):continue
        name=rel.as_posix();seen.add(name)
        try:
            if p.stat().st_size>256*1024:skipped+=1;unavailable.append(name);continue
            with p.open('rb') as f:raw=f.read(256*1024+1)
            if len(raw)>256*1024 or b'\x00' in raw:skipped+=1;unavailable.append(name);continue
            digest=hashlib.sha256(raw).hexdigest()
            if old.get(name)==digest:continue
            body=raw.decode('utf-8')
        except (OSError,UnicodeError):skipped+=1;unavailable.append(name);continue
        db.execute('INSERT OR IGNORE INTO blobs VALUES(?,?)',(digest,body));rid=db.execute('INSERT INTO revisions(root,path,digest) VALUES(?,?,?)',(key,name,digest)).lastrowid
        db.execute('INSERT OR REPLACE INTO current VALUES(?,?,?)',(key,name,rid));delete_chunks(db,key,name)
        lines=body.splitlines();
        db.executemany('INSERT INTO search VALUES(?,?,?,?,?)',((key,name,'\n'.join(lines[start:start+40]),rid,start+1) for start in range(0,len(lines),30)))
        changed+=1
    removed=set(old)-seen
    invalidated=set(old)&set(unavailable)
    for name in removed|invalidated:
        db.execute('INSERT INTO revisions(root,path,digest) VALUES(?,?,NULL)',(key,name));db.execute('DELETE FROM current WHERE root=? AND path=?',(key,name));delete_chunks(db,key,name)
    return {'root':key,'changed':changed,'removed':len(removed),'skipped_unreadable_or_large':skipped,'seen':len(seen),'unavailable':sorted(unavailable),'invalidated':len(invalidated)}

def query_terms(query):
    """Bounded lexical queries; support identifier names expressed as adjacent words."""
    raw=list(dict.fromkeys(re.findall(r'\w+',query.casefold(),flags=re.UNICODE)))[:16]
    terms=[t for t in raw if len(t)<=128]
    return list(dict.fromkeys(terms+[a+b for a,b in zip(terms,terms[1:]) if len(a+b)<=128]))

def ranked_search(db,root,query,limit=5,distinct=False):
    """Prefer different source revisions before additional chunks from the same file.
    Exact tokens/adjacent concatenations, not substring guesses or semantic search.
    """
    if type(limit) is not int or not 1<=limit<=100:raise ValueError('Limit must be 1–100')
    terms=query_terms(query)
    if not terms:return []
    match=' OR '.join('"'+t+'"' for t in terms)
    # Use a bounded result list after file-level grouping rather than a fixed
    # global top-K window that can be monopolized by a large source file.
    sql="""WITH hits AS MATERIALIZED (
       SELECT rowid AS chunk_id,path,revision,start_line,bm25(search) AS rank
       FROM search WHERE search MATCH ? AND root=?
    ), ranked AS (
       SELECT *,row_number() OVER(PARTITION BY revision ORDER BY rank,start_line) AS chunk_rank FROM hits
    ) SELECT chunk_id,path,revision,start_line FROM ranked """
    if distinct:sql+='WHERE chunk_rank=1 '
    sql+='ORDER BY chunk_rank,rank,path,start_line LIMIT ?'
    # Only fetch full source excerpts for selected chunks.
    chosen=db.execute(sql,(match,str(Path(root).resolve()),limit)).fetchall()
    rows=[(p,db.execute('SELECT body FROM search WHERE rowid=?',(i,)).fetchone()[0],r,l) for i,p,r,l in chosen]
    return [dict(path=p,body=b,revision=r,start_line=s) for p,b,r,s in rows]

def search(dbpath,root,query,limit=5):
    with contextlib.closing(connect(dbpath)) as db:
        db.execute("BEGIN")
        return ranked_search(db,root,query,limit)

def revision(dbpath,rid):
    with contextlib.closing(connect(dbpath)) as db:
        r=db.execute('SELECT r.root,r.path,r.digest,b.body FROM revisions r LEFT JOIN blobs b ON r.digest=b.digest WHERE r.id=?',(rid,)).fetchone()
    if not r:raise KeyError(rid)
    return dict(root=r[0],path=r[1],sha256=r[2],body=r[3])

def main():
    p=argparse.ArgumentParser();p.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite');s=p.add_subparsers(dest='cmd',required=True);i=s.add_parser('index');i.add_argument('root');q=s.add_parser('search');q.add_argument('root');q.add_argument('query');r=s.add_parser('revision');r.add_argument('id',type=int);a=p.parse_args()
    result=index(a.db,a.root) if a.cmd=='index' else search(a.db,a.root,a.query) if a.cmd=='search' else revision(a.db,a.id)
    print(json.dumps(result,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
