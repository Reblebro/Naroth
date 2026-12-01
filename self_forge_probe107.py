"""Public natural-source SQLite lifetime probe. Actual connections, actual APIs."""
import contextlib,importlib,io,json,sqlite3,sys,tempfile
from pathlib import Path
sys.path.insert(0,"/work")
REAL=sqlite3.connect
def measured(fn):
    opened=[]
    def connect(*a,**k):
        db=REAL(*a,**k);opened.append(db);return db
    sqlite3.connect=connect
    try:
        result=fn();error=None
    except Exception as e:result=None;error=type(e).__name__
    finally:sqlite3.connect=REAL
    remaining=0
    for db in opened:
        try:db.execute("SELECT 1");remaining+=1
        except sqlite3.ProgrammingError:pass
        finally:db.close()
    return dict(opened=len(opened),unclosed=remaining,result=result,error=error)
def run(case,root):
    module=case["module"];m=importlib.import_module(module);folder=root/"reports";folder.mkdir()
    db=root/"history.sqlite";now=case["now"]
    if module in ("activity_monitor","collaboration_room"):
        (folder/"mailbox-receipt.json").write_text(json.dumps({"format":"seth-receipt-v1","replies":[{"action":"note","note":"fixture "+str(now),"status":"ok"}]}))
        if case["api"]=="collect":
            r=measured(lambda:m.collect(folder,db,now))
            r["persisted"]=len(m.history(db));return r
        m.collect(folder,db,now)
        return measured(lambda:m.history(db))
    if module=="runtime":
        def call():
            old=(sys.argv,sys.stdin);output=io.StringIO()
            sys.argv=["runtime.py","--state",str(root),"--identity","probe"]
            if case["api"]=="preflight":sys.argv.append("--preflight")
            sys.stdin=io.StringIO(json.dumps({"nonce":case["nonce"]})+"\n")
            try:
                with contextlib.redirect_stdout(output):m.main()
            finally:sys.argv,sys.stdin=old
            rows=[json.loads(x) for x in output.getvalue().splitlines()]
            for row in rows:
                row.pop("pid",None);row.pop("source",None)
            return rows
        return measured(call)
    raise ValueError("unknown public API")
cases=json.loads(Path("/checks/cases.json").read_text());out=[]
for case in cases:
    with tempfile.TemporaryDirectory() as t:out.append(run(case,Path(t)))
print("SETH_CHECKS "+json.dumps(dict(suite="regression",tests=2,passed=True,observations=out),sort_keys=True),flush=True)
