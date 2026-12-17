"""Durable local native task queue. Pure inference tasks, no arbitrary commands.
A completed task is committed once; interrupted computations may be retried.
"""
import argparse,hashlib,json,sqlite3,time
from pathlib import Path
import client,verify as v
def db(path):
    c=sqlite3.connect(path,timeout=3,isolation_level=None);c.execute("PRAGMA journal_mode=WAL");c.execute("PRAGMA synchronous=FULL")
    c.execute("CREATE TABLE IF NOT EXISTS task(id TEXT PRIMARY KEY,prompt TEXT NOT NULL,tokens INTEGER NOT NULL,result TEXT,attempts INTEGER NOT NULL DEFAULT 0)")
    return c
def enqueue(path,prompt,tokens):
    v.require(type(prompt) is str and 0<len(prompt.encode())<=4096 and type(tokens) is int and 1<=tokens<=64,"task bounds")
    ident=v.sha(v.canon([prompt,tokens]))
    with db(path) as c:
        c.execute("BEGIN IMMEDIATE");v.require(c.execute("SELECT count(*) FROM task").fetchone()[0]<10000 or c.execute("SELECT 1 FROM task WHERE id=?",(ident,)).fetchone(),"queue capacity")
        c.execute("INSERT OR IGNORE INTO task(id,prompt,tokens) VALUES(?,?,?)",(ident,prompt,tokens));c.commit()
    return ident
def work(root,state):
    path=state/"tasks.sqlite"
    # The queue lock prevents duplicate workers; the client separately holds work.lock.
    import fcntl
    with (state/"queue.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with db(path) as c:
            row=c.execute("SELECT id,prompt,tokens FROM task WHERE result IS NULL AND attempts<3 ORDER BY rowid LIMIT 1").fetchone()
            if row is None:return None
            ident,prompt,tokens=row;c.execute("UPDATE task SET attempts=attempts+1 WHERE id=?",(ident,))
            result=client.complete(root,state,prompt,tokens)
            c.execute("BEGIN IMMEDIATE");c.execute("UPDATE task SET result=? WHERE id=? AND result IS NULL",(v.canon(result).decode(),ident));c.commit()
            return ident
def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--state",type=Path,required=True);p.add_argument("--prompt");p.add_argument("--tokens",type=int,default=8);a=p.parse_args()
    print(enqueue(a.state/"tasks.sqlite",a.prompt,a.tokens) if a.prompt is not None else work(a.root,a.state))
if __name__=="__main__":main()
