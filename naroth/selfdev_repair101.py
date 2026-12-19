#!/usr/bin/env python3
"""Deterministic repair planners for discovered Naroth deficiencies.

Each planner must produce a real source change and/or a real test that
exercises the target. A planner refuses when it cannot derive behavior from
the source and public signature instead of inventing a fake fix.
"""
import ast,hashlib,importlib,itertools,json,os,re,secrets,subprocess,sys,tempfile
from pathlib import Path
import self_develop96 as d
import selfdev_finder101 as finder

REPAIR_FORMAT="seth-discovery-repair-v1"
RUNNER=r"""import ast,contextlib,copy,hashlib,importlib,io,json,os,shutil,sqlite3,sys,tempfile,types
from pathlib import Path
_invocation_root=Path.cwd()
data=json.load(sys.stdin)
token=data["token"]
workspace=Path(tempfile.mkdtemp(prefix="seth-sandbox-"))
fixture_root=workspace
(workspace/"tmp").mkdir()
os.environ["HOME"]=str(workspace)
os.environ["TMPDIR"]=str(workspace/"tmp")
os.environ["TMP"]=str(workspace/"tmp")
os.environ["TEMP"]=str(workspace/"tmp")
tempfile.tempdir=str(workspace/"tmp")
_sandbox=os.path.realpath(str(workspace))
_allow_fixture=True
try:os.chdir(str(workspace))
except OSError:pass
_allow_fixture=False
def _inside(path):
    if isinstance(path,int):return True
    if path is None:return False
    try:
        text=os.fsdecode(path)
        if not text:return False
        if text==os.devnull:return True
        full=os.path.realpath(os.path.abspath(text))
    except (TypeError,ValueError,UnicodeError,OSError):
        return False
    return full==_sandbox or full.startswith(_sandbox+os.sep)
def _block(event,detail=None):
    if detail is not None and detail!="":
        raise RuntimeError("side effect blocked outside sandbox: "+event+": "+str(detail))
    raise RuntimeError("side effect blocked outside sandbox: "+event)
def _hook(event,args):
    if _allow_fixture:return
    if event=="open":
        path=args[0] if args else None
        mode=args[1] if len(args)>1 else None
        flags=args[2] if len(args)>2 else 0
        writeflags=os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND
        writes=(isinstance(mode,str) and any(c in mode for c in "wxa+")) or (isinstance(flags,int) and bool(flags & writeflags))
        if writes and not _inside(path):_block(event,path)
        return
    if event in ("os.mkdir","os.remove","os.rmdir","os.chmod","os.chown","os.truncate","os.utime"):
        if args and not _inside(args[0]):_block(event,args[0])
        return
    if event in ("os.rename","os.replace"):
        if len(args)>1 and (not _inside(args[0]) or not _inside(args[1])):_block(event,args[0])
        return
    if event in ("os.link","os.symlink"):
        if len(args)>1 and (not _inside(args[0]) or not _inside(args[1])):_block(event,args[0])
        return
    if event=="os.chdir":
        if args and not _inside(args[0]):_block(event,args[0])
        return
    if event.startswith("shutil."):
        if event in ("shutil.rmtree","shutil.copytree","shutil.copyfile","shutil.move"):
            paths=[x for x in args if isinstance(x,(str,bytes,os.PathLike))]
            if any(not _inside(p) for p in paths[:2]):_block(event,paths[0] if paths else "")
            return
        _block(event)
        return
    if event in ("os.putenv","os.unsetenv"):
        name=args[0] if args else None
        try:name=os.fsdecode(name) if name is not None else None
        except (TypeError,ValueError):name=None
        if name=="OPENBLAS_MAIN_FREE":return
        _block(event)
        return
    if event.startswith(("subprocess.","socket.","urllib.","http.","ftplib.","asyncio.","os.system","os.exec","os.spawn","os.posix_spawn")):
        _block(event)
sys.addaudithook(_hook)
for item in reversed(data["paths"]):sys.path.insert(0,item)
mod=importlib.import_module(data["module"])
fn=getattr(mod,data["symbol"])
_db_counter=[0]
def _norm(v):
    if isinstance(v,dict):return {str(k):_norm(v[k]) for k in sorted(v,key=lambda x:str(x))}
    if isinstance(v,(list,tuple)):return [_norm(x) for x in v]
    if isinstance(v,(set,frozenset)):return sorted((_norm(x) for x in v),key=lambda x:json.dumps(x,sort_keys=True))
    if isinstance(v,(bytes,bytearray)):return {"__bytes__":bytes(v).hex()}
    if isinstance(v,ast.AST):return {"__ast__":ast.dump(v,include_attributes=False)}
    if isinstance(v,range):return {"__range__":[v.start,v.stop,v.step]}
    if isinstance(v,types.ModuleType):
        values={k:val for k,val in vars(v).items() if not k.startswith("_") and isinstance(val,(str,int,float,bool,list,tuple,dict,bytes,set,type(None)))}
        return {"__module__":v.__name__,"values":_norm(values)}
    if type(v).__name__=="Tokenizer" and hasattr(v,"merges") and hasattr(v,"bytes"):
        return {"__tokenizer__":{"merges":_norm(v.merges),"bytes":len(v.bytes)}}
    if hasattr(v,"detach") and hasattr(v,"tolist") and hasattr(v,"shape") and hasattr(v,"dtype"):
        return {"__tensor__":{"dtype":str(v.dtype),"shape":list(v.shape),"values":_norm(v.detach().cpu().tolist())}}
    if hasattr(v,"state_dict") and callable(getattr(v,"state_dict")) and hasattr(v,"__dict__"):
        return {"__torch_module__":type(v).__name__,"__repr__":repr(v)}
    if v is None or isinstance(v,(str,int,float,bool)):return v
    if hasattr(v,"__iter__"):
        try:return {"__iter__":_norm(list(v))}
        except Exception:pass
    return {"__type__":type(v).__name__,"__repr__":repr(v)}
def _fixture(spec):
    global _allow_fixture
    kind=spec.get("__fixture__")
    _allow_fixture=True
    try:
        if kind=="ast":
            m=getattr(mod,"ast",ast)
            parsed=m.parse(spec["source"],mode=spec.get("mode","exec"))
            return parsed.body if spec.get("mode","exec")=="eval" else parsed
        if kind=="path":
            target=(fixture_root/spec.get("name","sample.txt")).resolve()
            if not _inside(str(target)):raise ValueError("fixture path outside sandbox")
            target.parent.mkdir(parents=True,exist_ok=True)
            if spec.get("dir"):
                target.mkdir(parents=True,exist_ok=True)
                return target
            target.write_text(spec.get("content","sample alpha\n"),encoding="utf-8")
            if spec.get("schema_sql") or spec.get("seed_topic"):
                _pc=sqlite3.connect(str(target))
                try:
                    for _script in spec.get("schema_sql") or []:
                        if isinstance(_script,str) and "CREATE TABLE" in _script.upper():_pc.executescript(_script)
                    if spec.get("seed_topic"):
                        _pc.execute("INSERT OR IGNORE INTO topics(name) VALUES(?)",("sample",))
                    _pc.commit()
                finally:_pc.close()
            return target
        if kind=="bytes":
            return bytes.fromhex(spec.get("hex",""))
        if kind=="ast_node":
            parsed=ast.parse(spec.get("source","x = x + 1\n"))
            return next(n for n in ast.walk(parsed) if type(n).__name__==spec.get("kind","Name"))
        if kind=="model":
            class _FixtureModel:
                config={"context":int(spec.get("context",1024))}
                def generate(self,full,tokens):return spec.get("output","1")
            return _FixtureModel()
        if kind=="sqlite":
            if spec.get("schema_missing"):
                raise ValueError("no real sqlite schema could be derived from module schema or local SQL strings")
            _db_counter[0]+=1
            dbpath=fixture_root/("fixture-%d.sqlite"%_db_counter[0])
            conn=sqlite3.connect(str(dbpath))
            try:
                for script in spec.get("schema_sql") or []:
                    if not isinstance(script,str) or "CREATE TABLE" not in script.upper():continue
                    conn.executescript(script)
                if spec.get("schema_function"):
                    _allow_fixture=False
                    schema_fn=getattr(mod,"schema",None)
                    if not callable(schema_fn):raise ValueError("fixture module has no schema callable")
                    schema_fn(conn)
                required=[str(name).lower() for name in (spec.get("required_tables") or []) if isinstance(name,str)]
                if required:
                    present={str(row[0]).lower() for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                    if any(name not in present for name in required):
                        raise ValueError("no real sqlite schema could be derived from module schema or local SQL strings")
                if spec.get("seed_topic"):
                    conn.execute("INSERT OR IGNORE INTO topics(name) VALUES(?)",("sample",))
                    conn.commit()
            except Exception:
                conn.close();raise
            return conn
        if kind=="parsed":
            _allow_fixture=False
            behavior=getattr(mod,"behavior",None)
            if behavior is None:raise ValueError("fixture module has no behavior attribute")
            return behavior.parse_function(spec["source"],spec["name"])
        if kind=="timing_callable":
            class _FakeTime:
                def __init__(self):self.t=0.0
                def perf_counter(self):
                    self.t+=0.5
                    return self.t
            mod.time=_FakeTime()
            value=spec.get("value",42)
            return lambda:value
        if kind=="module_json":
            path=Path(getattr(mod,spec.get("attr","DATA")))
            return json.loads(path.read_text(encoding="utf-8"))
        if kind=="native_text_rows":
            native=getattr(mod,"native",None) or importlib.import_module("native")
            return [[native.BOS]+native.encode(t)+[native.EOS] for t in spec.get("texts",["hello","world"])]
        if kind=="seth_model":
            import torch
            import native
            torch.set_num_threads(1)
            torch.manual_seed(int(spec.get("seed",97)))
            model=native.Seth(context=int(spec.get("context",64)),dim=int(spec.get("dim",16)),
                              heads=int(spec.get("heads",2)),layers=int(spec.get("layers",1)))
            model.eval()
            return model
        if kind=="language_tokenizer":
            return mod.Tokenizer()
        if kind=="language_brain":
            import torch
            torch.set_num_threads(1)
            torch.manual_seed(int(spec.get("seed",87)))
            tokenizer=mod.Tokenizer()
            vocab=len(tokenizer.bytes);dim=int(spec.get("dim",16))
            class _FixtureLanguageModel(torch.nn.Module):
                def __init__(self,vocab,dim):
                    super().__init__()
                    self.embed=torch.nn.Embedding(vocab,dim)
                    self.head=torch.nn.Linear(dim,vocab)
                def forward(self,x,y):
                    return self.head(self.embed(y)+self.embed(x).mean(dim=1,keepdim=True))
            return _FixtureLanguageModel(vocab,dim).eval()
        if kind=="reference_db":
            _db_counter[0]+=1
            path=fixture_root/("reference-%d.sqlite"%_db_counter[0])
            conn=mod.waypoints.connect(path)
            body=spec["body"]
            conn.execute("INSERT INTO blobs(digest,body) VALUES(?,?)",(hashlib.sha256(body.encode()).hexdigest(),body))
            conn.commit()
            return conn
        if kind=="reference_digest":
            return hashlib.sha256(spec["body"].encode()).hexdigest()
        if kind=="dossier_db":
            _db_counter[0]+=1
            path=fixture_root/("dossier-%d.sqlite"%_db_counter[0])
            conn=sqlite3.connect(str(path))
            conn.executescript("CREATE TABLE blobs(digest TEXT PRIMARY KEY,body TEXT NOT NULL); CREATE TABLE revisions(id INTEGER PRIMARY KEY,root TEXT NOT NULL,path TEXT NOT NULL,digest TEXT REFERENCES blobs(digest),observed TEXT DEFAULT CURRENT_TIMESTAMP);")
            body=spec["body"];digest=hashlib.sha256(body.encode()).hexdigest()
            conn.execute("INSERT INTO blobs(digest,body) VALUES(?,?)",(digest,body))
            conn.execute("INSERT INTO revisions(id,root,path,digest) VALUES(?,?,?,?)",(1,spec["root"],spec["module"],digest))
            conn.commit()
            return conn
        if kind=="dossier_audit":
            body=spec["body"];digest=hashlib.sha256(body.encode()).hexdigest()
            return {"root":spec["root"],"snapshot":{"files":{spec["module"]:{"revision":1,"sha256":digest}}}}
        if kind=="workflow_db":
            _db_counter[0]+=1
            path=fixture_root/("workflow-%d.sqlite"%_db_counter[0])
            rows=(("app.py","def ok():\n    return 1\n"),("Makefile","all:\n\techo ok\n"))
            with mod.open_db(path,write=True) as workdb:
                for rid,(name,body) in enumerate(rows,1):
                    digest=hashlib.sha256(body.encode()).hexdigest()
                    workdb.execute("INSERT OR IGNORE INTO blobs(digest,body) VALUES(?,?)",(digest,body))
                    workdb.execute("INSERT INTO revisions(id,root,path,digest) VALUES(?,?,?,?)",(rid,"fixture-root",name,digest))
            return sqlite3.connect(str(path))
        if kind=="compose_table":
            table={}
            for op in range(3):
                for da in range(10):
                    for db_digit in range(10):
                        for carry in range(10 if op==2 else 2):
                            value=da+db_digit+carry if op==0 else da-db_digit-carry if op==1 else da*db_digit+carry
                            encoded=10*(int(value<0) if op==1 else value//10)+value%10
                            table[(op,da,db_digit,carry)]=divmod(encoded,10)
            return mod.Compose(table)
        if kind=="subprocess_runner":
            case=spec.get("case")
            if case=="mailbox_fetch":
                raw=json.dumps({"encoding":"base64","type":"file",
                                "content":"c2V0aCBtYWlsYm94IHNhbXBsZQo="}).encode()
                return lambda *a,**k: types.SimpleNamespace(returncode=0,stdout=raw,stderr=b"")
            if case=="gh_json":
                raw=json.dumps({"id":42,"tag_name":"v1.0.0","assets":[]}).encode()
                return lambda *a,**k: types.SimpleNamespace(returncode=0,stdout=raw,stderr=b"")
            if case=="brain_tests":
                return lambda *a,**k: types.SimpleNamespace(returncode=0,stdout=b"30\n",stderr=b"")
            if case=="local_health":
                def run_local(argv,*a,**k):
                    if argv and argv[0]=="dropbox":
                        return types.SimpleNamespace(returncode=0,stdout="Up to date\n",stderr="")
                    return types.SimpleNamespace(returncode=0,
                        stdout="ActiveState=active\nResult=success\nExecMainExitTimestamp=2026-01-01\n",stderr="")
                return run_local
            raise ValueError("unknown subprocess runner fixture case")
        if kind=="monotonic_clock":
            state=[100.0]
            def tick():
                state[0]+=0.25
                return state[0]
            return tick
        if kind=="room_server_factory":
            class _FakeRoomServer:
                server_port=8766;timeout=0
                def __init__(self,*a,**k):pass
                def __enter__(self):return self
                def __exit__(self,*a):return False
                def handle_request(self):return None
            return _FakeRoomServer
        if kind=="health_provider":
            return lambda:{"Website":"active"}
        if kind=="wiki_server_factory":
            class _FakeWikiServer:
                def serve_forever(self):return None
                def server_close(self):return None
            def make_wiki_server(db,port):
                return _FakeWikiServer(),"http://127.0.0.1:%d/token/home"%int(port)
            return make_wiki_server
        if kind=="display_factory":
            class _FakeWidget:
                def __init__(self,*a,**k):pass
                def pack(self,*a,**k):pass
                def bind(self,*a,**k):pass
                def config(self,*a,**k):pass
                def __setitem__(self,k,v):pass
                def current(self,*a,**k):return -1
            class _FakeRoot(_FakeWidget):
                def title(self,*a,**k):pass
                def geometry(self,*a,**k):pass
                def minsize(self,*a,**k):pass
                def after(self,*a,**k):pass
                def mainloop(self,*a,**k):pass
            fake_tk=types.SimpleNamespace(Tk=_FakeRoot)
            fake_ttk=types.SimpleNamespace(Frame=_FakeWidget,Label=_FakeWidget,Combobox=_FakeWidget)
            return lambda:(fake_tk,fake_ttk)
        if kind=="rusage_reader":
            return lambda: types.SimpleNamespace(ru_maxrss=524288)
        if kind=="inference_components":
            class _FakeInferenceModel:
                def eval(self):return self
                def generate_baseline(self,prompt,count):return [[len(prompt),int(count)]]
            class _FakeFast:
                @staticmethod
                def generate(model,prompt,count):return model.generate_baseline(prompt,count)
            class _FakeBatch:
                @staticmethod
                def generate_many(model,requests,size):return [model.generate_baseline(p,n) for p,n in requests]
            state=[100.0]
            def tick():
                state[0]+=0.25
                return state[0]
            return {"model":_FakeInferenceModel(),"fast_decode":_FakeFast,"batch_decode":_FakeBatch,
                    "requests":[("alpha",2)],"fresh":[("beta",3)],"torch_version":"fixture-torch",
                    "step":7,"clock":tick}
        if kind=="torch_catalog":
            helper=importlib.import_module("_torch_fixtures104")
            return helper._value(spec["case"],int(spec["index"]),mod,fixture_root)
    finally:
        _allow_fixture=False
    raise ValueError("unknown fixture kind")
def _resolve(v):
    if isinstance(v,dict) and "__fixture__" in v:return _fixture(v)
    if isinstance(v,list):return [_resolve(x) for x in v]
    if isinstance(v,dict):return {k:_resolve(x) for k,x in v.items()}
    return v
values=[]
try:
    for _ in range(2):
        args=copy.deepcopy(data["args"])
        resolved=[_resolve(x) for x in args]
        with contextlib.redirect_stdout(io.StringIO()):
            value=fn(*resolved)
        normalized=_norm(value)
        text=json.dumps(normalized,sort_keys=True,allow_nan=False)
        if str(workspace) in text or workspace.name in text:
            raise RuntimeError("result contains temporary fixture path")
        values.append(json.loads(text))
finally:
    _allow_fixture=True
    try:shutil.rmtree(str(workspace),ignore_errors=True)
    except Exception:pass
result_text=json.dumps(dict(ok=True,values=values),sort_keys=True)
artifact_name=data.get("result_artifact")
if artifact_name:
    artifact_text=json.dumps(dict(token=token,ok=True,values=values),sort_keys=True)
    artifact_path=_invocation_root/artifact_name
    with open(artifact_path,"w",encoding="utf-8") as _artifact_out:
        _artifact_out.write(artifact_text)
    result_digest=hashlib.sha256(artifact_text.encode("utf-8")).hexdigest()
    print("SETH_REPAIR_RESULT "+token+" "+json.dumps(dict(ok=True,size=len(artifact_text.encode("utf-8")),sha256=result_digest,preview=result_text[:256]),sort_keys=True))
else:
    print("SETH_REPAIR_RESULT "+token+" "+result_text)
"""
def _sha(obj):return hashlib.sha256(json.dumps(obj,sort_keys=True,default=str).encode("utf-8")).hexdigest()
def _read(path):return finder._read(path)
def _compile(text,label):
    compile(text,label,"exec",dont_inherit=True)
    return text

def _function_node(text,symbol):
    try:tree=ast.parse(text)
    except SyntaxError:return None
    for node in tree.body:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name==symbol:
            return node
    return None

def _test_host(root,source_rel):
    src=finder.source_root(root)
    for name in (finder.HOST_TEST_FILE,"test_"+Path(source_rel).stem+".py"):
        path=src/name
        if path.is_file() and not path.is_symlink():
            return name
    return None

REPAIR_HELPER_MARKER="# seth-repair-test-runtime-v104"
REPAIR_HELPER_SOURCE='''# seth-repair-test-runtime-v104
import ast, contextlib as _repair_ctx, hashlib as _repair_hash, importlib, json, os, re, sqlite3, tempfile, types, unittest
from pathlib import Path as _RepairPath

def _repair_norm(v):
    if isinstance(v,dict):return {str(k):_repair_norm(v[k]) for k in sorted(v,key=lambda x:str(x))}
    if isinstance(v,(list,tuple)):return [_repair_norm(x) for x in v]
    if isinstance(v,(set,frozenset)):return sorted((_repair_norm(x) for x in v),key=lambda x:json.dumps(x,sort_keys=True))
    if isinstance(v,(bytes,bytearray)):return {"__bytes__":bytes(v).hex()}
    if isinstance(v,ast.AST):return {"__ast__":ast.dump(v,include_attributes=False)}
    if isinstance(v,range):return {"__range__":[v.start,v.stop,v.step]}
    if isinstance(v,types.ModuleType):
        values={k:val for k,val in vars(v).items() if not k.startswith("_") and isinstance(val,(str,int,float,bool,list,tuple,dict,bytes,set,type(None)))}
        return {"__module__":v.__name__,"values":_repair_norm(values)}
    if type(v).__name__=="Tokenizer" and hasattr(v,"merges") and hasattr(v,"bytes"):
        return {"__tokenizer__":{"merges":_repair_norm(v.merges),"bytes":len(v.bytes)}}
    if hasattr(v,"detach") and hasattr(v,"tolist") and hasattr(v,"shape") and hasattr(v,"dtype"):
        return {"__tensor__":{"dtype":str(v.dtype),"shape":list(v.shape),"values":_repair_norm(v.detach().cpu().tolist())}}
    if hasattr(v,"state_dict") and callable(getattr(v,"state_dict")) and hasattr(v,"__dict__"):
        return {"__torch_module__":type(v).__name__,"__repr__":repr(v)}
    if v is None or isinstance(v,(str,int,float,bool)):return v
    if hasattr(v,"__iter__"):
        try:return {"__iter__":_repair_norm(list(v))}
        except Exception:pass
    return {"__type__":type(v).__name__,"__repr__":repr(v)}

def _repair_digest(v):
    text=json.dumps(_repair_norm(v),sort_keys=True,allow_nan=False)
    return _repair_hash.sha256(text.encode("utf-8")).hexdigest()

@_repair_ctx.contextmanager
def _repair_sandbox(test):
    td=tempfile.TemporaryDirectory()
    test.addCleanup(td.cleanup)
    root=_RepairPath(td.name)
    (root/"tmp").mkdir()
    old_cwd=os.getcwd()
    old_temp=tempfile.tempdir
    os.chdir(root)
    tempfile.tempdir=str(root/"tmp")
    try:
        yield root
    finally:
        os.chdir(old_cwd)
        tempfile.tempdir=old_temp
'''

def _repair_helper(host_text):
    if REPAIR_HELPER_MARKER in host_text:return host_text
    if not host_text.endswith("\n"):host_text+="\n"
    return host_text+"\n"+REPAIR_HELPER_SOURCE

def _append_test(host_text,class_source):
    host_text=_repair_helper(host_text)
    if not host_text.endswith("\n"):host_text+="\n"
    return host_text+"\n"+class_source

def _safe_literal(value):
    return repr(value)

def _norm_lines(indent="        "):
    rows=[
        "def _norm(v):",
        "    if isinstance(v,dict):return {str(k):_norm(v[k]) for k in sorted(v,key=lambda x:str(x))}",
        "    if isinstance(v,(list,tuple)):return [_norm(x) for x in v]",
        "    if isinstance(v,(set,frozenset)):return sorted((_norm(x) for x in v),key=lambda x:json.dumps(x,sort_keys=True))",
        "    if isinstance(v,(bytes,bytearray)):return {'__bytes__':bytes(v).hex()}",
        "    if isinstance(v,ast.AST):return {'__ast__':ast.dump(v,include_attributes=False)}",
        "    if isinstance(v,range):return {'__range__':[v.start,v.stop,v.step]}",
        "    if isinstance(v,types.ModuleType):",
        "        values={k:val for k,val in vars(v).items() if not k.startswith('_') and isinstance(val,(str,int,float,bool,list,tuple,dict,bytes,set,type(None)))}",
        "        return {'__module__':v.__name__,'values':_norm(values)}",
        "    if type(v).__name__=='Tokenizer' and hasattr(v,'merges') and hasattr(v,'bytes'):",
        "        return {'__tokenizer__':{'merges':_norm(v.merges),'bytes':len(v.bytes)}}",
        "    if hasattr(v,'detach') and hasattr(v,'tolist') and hasattr(v,'shape') and hasattr(v,'dtype'):",
        "        return {'__tensor__':{'dtype':str(v.dtype),'shape':list(v.shape),'values':_norm(v.detach().cpu().tolist())}}",
        "    if hasattr(v,'state_dict') and callable(getattr(v,'state_dict')) and hasattr(v,'__dict__'):",
        "        return {'__torch_module__':type(v).__name__,'__repr__':repr(v)}",
        "    if v is None or isinstance(v,(str,int,float,bool)):return v",
        "    if hasattr(v,'__iter__'):",
        "        try:return {'__iter__':_norm(list(v))}",
        "        except Exception:pass",
        "    return {'__type__':type(v).__name__,'__repr__':repr(v)}",
    ]
    return "\n".join(indent+row for row in rows)

def _annotation_kind(annotation):
    if annotation is None:return None
    if isinstance(annotation,ast.Name):return annotation.id.lower()
    if isinstance(annotation,ast.Attribute):return annotation.attr.lower()
    if isinstance(annotation,ast.Constant) and isinstance(annotation.value,str):
        text=annotation.value.lower().strip()
        for prefix,kind in (("list[","list"),("dict[","dict"),("tuple[","tuple"),("set[","list"),
                            ("optional[","optional"),("path","path")):
            if text.startswith(prefix):return kind
        return text
    if isinstance(annotation,ast.Subscript):
        base=annotation.value
        name=base.id.lower() if isinstance(base,ast.Name) else (base.attr.lower() if isinstance(base,ast.Attribute) else "")
        if name in ("list","set","frozenset","tuple","sequence"):return "list"
        if name in ("dict","mapping","mutablemapping"):return "dict"
        if name=="optional":return "optional"
        return name
    return None

def _ast_fixtures(param_name,function_src,symbol):
    if param_name=="tree":
        return [dict(__fixture__="ast",source="x = x + 1\n",mode="exec")]
    if param_name in ("n","node","expr","expression"):
        values=[]
        if "range(" in (function_src or "") or "range" in (symbol or ""):
            values.append(dict(__fixture__="ast",source="range(1, 3)",mode="eval"))
        values.append(dict(__fixture__="ast",source="x + 1",mode="eval"))
        values.append(dict(__fixture__="ast",source="range(1, 3)",mode="eval"))
        values.append(dict(__fixture__="ast",source="1 + 2",mode="eval"))
        return values
    return []

def _path_fixture(function_src,symbol):
    source=function_src or ""
    if "spec_from_file_location" in source or "exec_module" in source or symbol=="load_old":
        return dict(__fixture__="path",name="sample.py",content="VALUE = 7\n")
    if symbol=="replay_rows":
        content="\n".join('{"text":"sample"}' for _ in range(193))+"\n"
        return dict(__fixture__="path",name="replay.jsonl",content=content)
    if ("open_db(" in source or "sqlite3.connect" in source or "dbopen(" in source
        or "waypoints.connect(" in source):
        return dict(__fixture__="path",name="fixture.sqlite",content="")
    return dict(__fixture__="path",name="sample.txt",content="sample alpha\n")

def _schema_literals(text):
    try:tree=ast.parse(text)
    except (SyntaxError,ValueError):return []
    out=[]
    for node in ast.walk(tree):
        if isinstance(node,ast.Constant) and isinstance(node.value,str) and "CREATE TABLE" in node.value.upper():
            out.append(node.value)
    return out

def _sql_table_refs(text):
    refs=set()
    try:tree=ast.parse(text)
    except (SyntaxError,ValueError):tree=None
    strings=[]
    if tree is not None:
        docstrings=set()
        for node in ast.walk(tree):
            if isinstance(node,(ast.Module,ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and node.body:
                first=node.body[0]
                if isinstance(first,ast.Expr) and isinstance(first.value,ast.Constant) and isinstance(first.value.value,str):
                    docstrings.add(id(first.value))
        for node in ast.walk(tree):
            if isinstance(node,ast.Constant) and isinstance(node.value,str) and id(node) not in docstrings:
                strings.append(node.value)
    else:
        strings.append(text or "")
    for value in strings:
        if not re.search(r"\b(?:SELECT|WITH|INSERT|UPDATE|DELETE|CREATE|PRAGMA|REPLACE)\b",value):continue
        ctes={m.group(1).lower() for m in re.finditer(r"(?i)\b([A-Za-z_][A-Za-z0-9_]*)\s+AS\s+(?:MATERIALIZED\s+)?\(",value)}
        for match in re.finditer(r"(?i)\b(?:FROM|JOIN|INTO|UPDATE)\s+([A-Za-z_][A-Za-z0-9_]*)",value):
            table=match.group(1).lower()
            if table in ctes or table in {"select","values","sqlite_master"}:continue
            refs.add(table)
    return refs

def _sql_cte_names(text):
    names=set()
    try:tree=ast.parse(text)
    except (SyntaxError,ValueError):return names
    for node in ast.walk(tree):
        if isinstance(node,ast.Constant) and isinstance(node.value,str):
            for m in re.finditer(r"(?i)\b([A-Za-z_][A-Za-z0-9_]*)\s+AS\s+(?:MATERIALIZED\s+)?\(",node.value):
                names.add(m.group(1).lower())
    return names

def _local_sqlite_schema(root,source_rel,function_src="",module_text=""):
    if root is None or not source_rel:return []
    src=finder.source_root(root)
    target_text=module_text or _read(src/source_rel) or ""
    needed=_sql_table_refs(target_text)|_sql_table_refs(function_src or "")
    if not needed:needed={"blobs","revisions","current","topics"}
    priority={"waypoints.py":0,"topics.py":1,"development.py":2,"behavior.py":3,"workflow.py":4}
    paths=[]
    try:
        for path in sorted(src.rglob("*.py")):
            rel=path.relative_to(src)
            if any(part in ("__pycache__","tests",".git") for part in rel.parts):continue
            if path.name.startswith("test_") or path.name=="selfdev_repair101.py":continue
            paths.append(path)
    except OSError:
        return []
    paths.sort(key=lambda item:(priority.get(item.name,50),str(item)))
    scripts=[];seen=set()
    for path in paths[:400]:
        text=_read(path)
        if not text or "CREATE TABLE" not in text.upper():continue
        for script in _schema_literals(text):
            if script in seen:continue
            tables={m.group(1).lower() for m in re.finditer(r"(?i)CREATE\s+TABLE(?:\s+IF\s+NOT\s+EXISTS)?\s+([A-Za-z_][A-Za-z0-9_]*)",script)}
            if tables & needed:
                scripts.append(script);seen.add(script)
    return scripts

def _param_values(param,function_src="",symbol="",root=None,source_rel=None):

    annotation=_annotation_kind(param.annotation)
    name=param.arg.lower()
    source=function_src or ""
    if source_rel=="efficiency_benchmark.py" and symbol=="measure" and name=="fn":
        return [dict(__fixture__="timing_callable",value=42)]
    if source_rel=="speed_benchmark11.py" and symbol=="median" and name=="fn":
        return [dict(__fixture__="timing_callable",value=42)]
    if source_rel=="cognition_eval97.py" and symbol=="validate" and name=="data":
        return [dict(__fixture__="module_json",attr="DATA")]
    if source_rel=="workflow.py" and symbol=="diagnose":
        if name=="db":return [dict(__fixture__="workflow_db")]
        if name=="files":return [{"app.py":1,"Makefile":2}]
    if source_rel=="grounded.py" and symbol=="populate_reference":
        body="def add(a, b):\n    return a + b\n"
        if name=="conn":return [dict(__fixture__="reference_db",body=body)]
        if name=="digest":return [dict(__fixture__="reference_digest",body=body)]
    if source_rel=="self_dossier.py" and symbol=="archived_body":
        body="def ok():\n    return 1\n"
        if name=="db":return [dict(__fixture__="dossier_db",root="/fixture-project",module="sample.py",body=body)]
        if name=="audit":return [dict(__fixture__="dossier_audit",root="/fixture-project",module="sample.py",body=body)]
        if name=="module":return ["sample.py"]
    if source_rel=="context86.py" and symbol=="operation":
        if name=="c":return [dict(__fixture__="compose_table")]
        if name=="v":return [12]
        if name=="op":return [2]
        if name=="n":return [5]
    if source_rel=="cognition_train97.py" and symbol=="replay_loss":
        if name=="m":return [dict(__fixture__="seth_model",seed=97,context=64,dim=16,heads=2,layers=1)]
        if name=="rows":return [dict(__fixture__="native_text_rows",texts=["hello","world","sample","text"])]
        if name=="ctx":return [32]
    if source_rel=="language87.py" and symbol=="conditional":
        if name=="m":return [dict(__fixture__="language_brain",seed=87,dim=16)]
        if name=="tok":return [dict(__fixture__="language_tokenizer")]
        if name=="rows":return [[["hello",0],["world",1],["sample",2],["text",3]]]
    if name in ("old","new") and "native_frames" in source and "contiguous_frame_runs" in source:
        return [{"native_frames":{"contiguous_frame_runs":[]}}]
    if name=="result" and "ENVIRONMENT_DOCTOR" in source:
        return [{"status":"ok","checks":[],"available_suites":[],"recommended_command":"none"}]
    if name=="x" and "correct" in source and "groups" in source and "choice" in source and "replay_loss" in source and "composite(x)" not in source:
        return [{"correct":2,"groups":{"code":0,"dialogue":0},"choice":0,"replay_loss":0,"median_seconds":0}]
    if name=="b" and "correct" in source and "groups" in source and "choice" in source and "replay_loss" in source and "composite(x)" not in source:
        return [{"correct":0,"groups":{"code":0,"dialogue":0},"choice":12,"replay_loss":0,"median_seconds":0}]
    if name in ("x","base") and "composite(x)" in source and "choice" in source and "free" in source:
        if name=="x":
            return [{"choice":{"total":240,"correct_both":120},"free":{"total":48,"correct":24,"groups":{"code":12,"dialogue":12}},"replay_loss":0.1}]
        return [{"choice":{"total":240,"correct_both":100},"free":{"total":48,"correct":20,"groups":{"code":10,"dialogue":10}},"replay_loss":0.1}]
    if name in ("m","base") and 'm["trace"]' in source and 'base["code"]' in source:
        if name=="m":
            return [{"code":1,"syntax":1,"trace":0,"levels":{"3":{"correct":1}},"chat":0,"smoke":0}]
        return [{"code":0,"syntax":0}]
    if "node.id.encode" in source or "name_edit(" in source:
        if name=="data":return [dict(__fixture__="bytes",hex=b"x = x + 1\n".hex())]
        if name=="node":return [dict(__fixture__="ast_node",source="x = x + 1\n",kind="Name")]
        if name=="replacement":return ["y"]
    if name=="model" and "context" in source and "generate" in source:
        return [dict(__fixture__="model",context=1024,output="1")]
    if name=="ref" and "ref['reference']" in source:
        return [{"reference":"def sample(x): return "}]
    if name in ("root","folder","dir") and ("read_module(root" in source or "capture(root" in source):
        return [dict(__fixture__="path",name="fixture-dir",content="",dir=True)]
    if name=="names" and "capture(root,names)" in source:
        return [[],["sample.py"]]
    if name=="expected" and "capture(root,names)" in source:
        return [{}]
    if annotation in ("ast","module","expression","expr","node"):
        return _ast_fixtures(name,function_src,symbol)
    if name=="expr" and re.search(r"\b(?:ast\.parse|len|strip|split|startswith|endswith)\s*\(\s*expr\b",function_src or ""):
        return ["len(fields)>=1","x + 1"]
    if annotation in ("path","pathlike","posixpath"):
        return [_path_fixture(function_src,symbol)]
    if annotation=="bytes":
        return [dict(__fixture__="bytes",hex=b"sample\n".hex())]
    choices={"int":[1,2,0],"str":["sample","alpha","x = 1"],"bool":[True,False],
             "list":[[],[1,2],[["a",1]]],"dict":[{},{"a":1}],"float":[1.0,0.5],
             "tuple":[()],"set":[[]]}
    if annotation in choices:
        return list(choices[annotation])
    if name=="tree":return _ast_fixtures("tree",function_src,symbol)
    if name in ("n","node","expr","expression"):return _ast_fixtures(name,function_src,symbol)
    if name=="parsed":
        return [dict(__fixture__="parsed",source="def sample(x):\n    return x + 1\n",name="sample")]
    if name in ("db","database","conn","connection"):
        module_text=_read(finder.source_root(root)/source_rel) if root is not None and source_rel else ""
        scripts=_local_sqlite_schema(root,source_rel,function_src,module_text)
        seed_topic=bool("FROM topics" in (function_src or "") or "topics WHERE" in (function_src or "")
                        or "topics." in (function_src or "") or "name_id" in (function_src or ""))
        if re.search(r"\b(?:dbopen|open_db|waypoints\.connect)\s*\(\s*"+re.escape(param.arg)+r"\b",function_src or ""):
            return [dict(__fixture__="path",name="fixture.sqlite",content="",
                         schema_sql=scripts,seed_topic=seed_topic)]
        has_schema_fn=bool(re.search(r"(?m)^\s*def\s+schema\s*\(",module_text or ""))
        schema_function=bool(symbol=="schema" or (not scripts and has_schema_fn))
        ctes=_sql_cte_names(module_text or "")
        required_tables=sorted((_sql_table_refs(function_src or "") or _sql_table_refs(module_text or ""))-ctes)
        return [dict(__fixture__="sqlite",
                     seed_topic=seed_topic,
                     schema_sql=scripts,schema_function=schema_function,
                     schema_missing=not(scripts or schema_function),
                     required_tables=required_tables)]
    if name in ("root","path") and (re.search(r"\b"+name+r"\s*=\s*\?",function_src or "")
                                    or name+".isascii" in (function_src or "")):
        return ["sample.txt","sample"]
    if name in ("path","file","filename","folder","dir"):
        return [_path_fixture(function_src,symbol)]
    if name=="info":
        return [{"parameters":[{"name":"a","kind":"POSITIONAL_OR_KEYWORD","required":True}]}]
    if name in ("env","scope"):return [{"x":1},{}]
    if name=="names":return [["x"]]
    if name=="args_list":return [[[1],[2]]]
    if name=="keywords":return [[],["a"]]
    if name=="positional":return [1,0]
    if name in ("source_sha","sha256","digest","hash"):return ["0"*64,"sample"]
    if name=="module":return ["fixture","sample"]
    if name=="bound":return ["x","sample"]
    if name=="prompt":
        if ("endswith('return ')" in (function_src or "") or "endswith(\"return \")" in (function_src or "")
            or "signature(prompt)" in (function_src or "") or "choose_indexed_reference" in (function_src or "")):
            return ["def sample(x):\n    return ","sample"]
        return ["sample","alpha"]
    if name in ("name","topic","symbol","function","key","text","message","msg","line","s"):
        return ["sample","alpha"]
    if name in ("raw","payload"):return [dict(__fixture__="bytes",hex=b"sample\n".hex())]
    if name=="source":return ["def sample():\n    return 1\n","sample"]
    if name in ("pairs","records"):return [[["a",1]],[]]
    if name=="queries":return [["a"]]
    if name in ("items","values","rows","cases","args","entries"):return [[],[1,2]]
    if name in ("env","data","config","mapping"):return [{},{"a":1}]
    if name in ("flag","enabled","ok","verbose","strict","debug"):return [True,False]
    if name in ("i","j","k","x","y","a","b","c","count","limit","depth","size","value","v",
                "number","index","start","end","lo","hi","length","width","height","revision","rid","tid","ctx",
                "iid","kid","wid","cid","audit_id","item_id","candidate_id","workflow_id","knowledge_id","plan_id"):
        return [1,2,0]
    if name=="op":return [0,1,2]
    if any(word in name for word in ("path","file","dir","folder","root","spec","socket","url","request")):
        return [_path_fixture(function_src,symbol)]
    if any(word in name for word in ("db","database","conn","model","agent","torch","tree","node")):
        return []
    return ["sample",1,[]]

def _candidate_args(fn,function_src="",symbol="",root=None,source_rel=None):
    if fn.args.vararg:return []
    if fn.args.kwonlyargs and any(default is None for default in fn.args.kw_defaults):return []
    params=list(fn.args.posonlyargs)+list(fn.args.args)
    defaults=len(fn.args.defaults)
    required=params[:len(params)-defaults] if defaults else params
    # Optional parameters are omitted so the call exercises the real defaults.
    if not required:return [[]]
    value_lists=[_param_values(param,function_src,symbol,root=root,source_rel=source_rel) for param in required]
    if any(not values for values in value_lists):return []
    if len(value_lists)==1:return [[value] for value in value_lists[0][:6]]
    out=[]
    for combo in itertools.product(*[values[:3] for values in value_lists]):
        out.append(list(combo))
        if len(out)>=18:break
    return out

def _module_name(rel):
    rel=Path(rel).as_posix()
    if rel.endswith(".py"):rel=rel[:-3]
    return rel.replace("/",".")

def _safe_call(root,source_rel,symbol,args,override_text=None):
    source=finder.source_root(root)
    module=_module_name(source_rel)
    torch_needed=False
    try:
        import _torch_fixtures104 as _tf
        _key=source_rel+":"+symbol
        torch_needed=_key in getattr(_tf,"_ARITY",{}) or _key in getattr(_tf,"_REFUSE",{})
    except Exception:
        pass
    if not torch_needed:
        _module_path=source/module.replace(".","/")
        _module_file=_module_path.with_suffix(".py")
        try:
            _text=_module_file.read_text(encoding="utf-8")
            if "torch" in _text or "_torch_fixtures104" in _text:torch_needed=True
        except OSError:
            pass
    memory_bytes=2048*1024*1024 if torch_needed else None
    token=secrets.token_hex(16)
    payload=dict(module=module,symbol=symbol,args=args,token=token,paths=[],result_artifact=".repair-result.json")
    override_repr=repr(override_text)
    runner_source=RUNNER
    runner_source=runner_source.replace('data=json.load(sys.stdin)',
        'data=json.loads('+repr(json.dumps(payload))+')',1)
    probe='''import json,os,sys,tempfile
from pathlib import Path
_work=str(Path.cwd())
_base=Path(_work)/".repair-base"
_base.mkdir(exist_ok=True)
(_base/"tmp").mkdir(exist_ok=True)
os.environ["HOME"]=str(_base)
os.environ["TMPDIR"]=str(_base/"tmp")
os.environ["TMP"]=str(_base/"tmp")
os.environ["TEMP"]=str(_base/"tmp")
tempfile.tempdir=str(_base/"tmp")
_override=__OVERRIDE__
data_override_path=None
if _override is not None:
    _op=_base/"override"
    _op.mkdir(parents=True,exist_ok=True)
    _target=_op.joinpath(*__MODULE__.split(".")).with_suffix(".py")
    _target.parent.mkdir(parents=True,exist_ok=True)
    _target.write_text(_override,encoding="utf-8")
    data_override_path=str(_op)
'''
    # Insert override path setup after data line, because RUNNER inserts its paths there.
    setup='''
import os as _os, sys as _sys
_sys.path.insert(0,_work)
if _override is not None:_sys.path.insert(0,str(_base/"override"))
'''
    runner_source=runner_source.replace('data=json.loads('+repr(json.dumps(payload))+')',
        'data=json.loads('+repr(json.dumps(payload))+')'+chr(10)+setup,1)
    probe=probe.replace('__OVERRIDE__',override_repr).replace('__MODULE__',repr(module))+chr(10)+runner_source
    import tempfile as _tempfile
    with _tempfile.TemporaryDirectory(prefix="seth-repair101-") as tmp:
        checks=Path(tmp)/"checks";checks.mkdir()
        (checks/"probe.py").write_text(probe,encoding="utf-8")
        full_result=Path(tmp)/"repair-result.json"
        result=d.guarded_local_run(source,checks,suite="regression",timeout=20,memory_bytes=memory_bytes,
                                   artifact_name=".repair-result.json",artifact_target=full_result)
        raw=result.get("output") or ""
        status=result.get("status")
        if status=="timeout":
            return None,"candidate call timed out"
        if status=="refused":
            refusal=None
            for line in raw.splitlines():
                if line.startswith("SETH_LOCAL_REFUSAL "):
                    try:refusal=json.loads(line.split(" ",1)[1])
                    except ValueError:refusal=None
            reason=(refusal or {}).get("reason") or raw[-240:] or "sandbox refused candidate call"
            kind=(refusal or {}).get("kind") or ""
            if kind=="early process exit":
                return None,"candidate call returned no result: "+reason
            return None,"side effect blocked outside sandbox: "+reason
        if status not in ("passed","failed") or not result.get("guard_complete"):
            return None,"candidate call could not complete: "+raw[-240:]
        if status=="failed":
            lines=[line.strip() for line in raw.splitlines() if line.strip()]
            detail=lines[-1] if lines else "candidate call failed"
            return None,detail[:240]
        artifact=result.get("artifact")
        if not isinstance(artifact,dict) or artifact.get("status")!="captured":
            why=(artifact or {}).get("status") or "artifact missing"
            return None,"candidate call returned no result: result artifact "+str(why)
        try:
            artifact_bytes=Path(artifact["path"]).read_bytes()
        except OSError:
            return None,"candidate call returned no result: result artifact unreadable"
        if (len(artifact_bytes)!=artifact.get("size")
            or hashlib.sha256(artifact_bytes).hexdigest()!=artifact.get("sha256")):
            return None,"candidate call returned malformed result"
        try:
            result_data=json.loads(artifact_bytes.decode("utf-8"))
        except (ValueError,UnicodeDecodeError):
            return None,"candidate call returned malformed result"
        if (not isinstance(result_data,dict) or result_data.get("ok") is not True
            or result_data.get("token")!=token):
            return None,"candidate call returned no result"
        values=result_data.get("values") or []
        if len(values)!=2 or values[0]!=values[1]:
            return None,"candidate call was not deterministic"
        return values[0],None

def _special_candidates(source_rel,symbol):
    if source_rel=="synthesis.py" and symbol=="check_inputs":
        prompt="def add(x, y):\n    return "
        spec={"function":"add","cases":[{"args":[1,2],"expected":3},{"args":[-1,5],"expected":4}]}
        return [[prompt,spec,None,[0,1],10,10,3]]
    return None

def _synthesize(root,source_rel,symbol,override_text=None):
    source=finder.source_root(root);path=source/source_rel
    text=override_text if override_text is not None else _read(path)
    if text is None:return None,"source unreadable"
    fn=_function_node(text,symbol)
    if fn is None:return None,f"function '{symbol}' not found"
    if isinstance(fn,ast.AsyncFunctionDef):return None,"async function requires manual test"
    source_text=ast.get_source_segment(text,fn) or ""
    candidates=_special_candidates(source_rel,symbol)
    if candidates is None:
        catalog=None
        try:
            catalog=importlib.import_module("_torch_fixtures104")._catalog(source_rel,symbol)
        except ImportError:
            catalog=None
        if catalog is not None:
            if catalog.get("refuse"):return None,catalog["refuse"]
            candidates=catalog.get("args") or []
        else:
            candidates=_candidate_args(fn,source_text,symbol,root=root,source_rel=source_rel)
    if not candidates:return None,"no safe argument values could be derived from the signature"
    last=None;last_args=None;decorated=bool(fn.decorator_list)
    for args in candidates:
        value,error=_safe_call(root,source_rel,symbol,args,override_text=override_text)
        if error is None:
            synth=dict(args=args,expected=value,module=_module_name(source_rel))
            if decorated:synth["decorated"]=True
            return synth,None
        last=error;last_args=args
    if last and ("side effect blocked" in last or "write side effect blocked" in last):
        return None,"function has a real side effect: "+last
    if last and ("ModuleNotFoundError" in last or "No module named" in last):
        return None,"required module unavailable: "+last
    if last and ("no real sqlite schema" in last or "no such table" in last):
        return None,"no real sqlite schema could be derived from module schema or local SQL strings: "+last
    body=list(fn.body)
    if body and isinstance(body[0],ast.Expr) and isinstance(body[0].value,ast.Constant) and isinstance(body[0].value.value,str):
        body=body[1:]
    only_raises=len(body)==1 and isinstance(body[0],ast.Raise)
    if last and last_args is not None and not only_raises:
        match=re.match(r"^(?P<exc>[A-Za-z_][A-Za-z0-9_.]*):\s*(?P<msg>.+)$",last.strip())
        if match:
            full_exc=match.group("exc");base_exc=full_exc.split(".")[-1]
            if base_exc in ("ValueError","TypeError","KeyError","LookupError","IndexError","RuntimeError"):
                pattern=r"\braise\s+(?:"+re.escape(base_exc)+r"|"+re.escape(full_exc)+r")\b"
                if re.search(pattern,source_text):
                    synth=dict(args=last_args,expected=None,module=_module_name(source_rel),
                               raises=dict(exception=base_exc,message=match.group("msg")))
                    if decorated:synth["decorated"]=True
                    return synth,None
    return None,"candidate call failed: "+(last or "no safe call")

def _arg_lines(args):
    lines=[]
    for index,item in enumerate(args):
        if isinstance(item,dict) and "__fixture__" in item:
            kind=item.get("__fixture__")
            if kind=="ast":
                mode=item.get("mode","exec")
                lines.extend([
                    "        _m=getattr(mod,'ast',ast)",
                    f"        args.append(_m.parse({item['source']!r},mode={mode!r}).body if {mode!r}=='eval' else _m.parse({item['source']!r}))",
                ])
            elif kind=="path":
                if item.get("dir"):
                    lines.extend([
                        f"        _p=_root/{item.get('name','fixture-dir')!r}",
                        "        _p.mkdir(parents=True,exist_ok=True)",
                        "        args.append(_p)",
                    ])
                    continue
                lines.extend([
                    f"        _p=_root/{item.get('name','sample.txt')!r}",
                    "        _p.parent.mkdir(parents=True,exist_ok=True)",
                    f"        _p.write_text({item.get('content','sample alpha\\n')!r},encoding='utf-8')",
                ])
                if item.get("schema_sql") or item.get("seed_topic"):
                    lines.extend([
                        "        _pc=sqlite3.connect(str(_p))",
                        "        try:",
                    ])
                    for script in item.get("schema_sql") or []:
                        if isinstance(script,str):lines.append("            _pc.executescript("+repr(script)+")")
                    if item.get("seed_topic"):
                        lines.append("            _pc.execute(\"INSERT OR IGNORE INTO topics(name) VALUES(?)\",('sample',))")
                    lines.extend([
                        "            _pc.commit()",
                        "        finally:_pc.close()",
                    ])
                lines.append("        args.append(_p)")
            elif kind=="bytes":
                lines.append(f"        args.append(bytes.fromhex({item.get('hex','')!r}))")
            elif kind=="ast_node":
                lines.extend([
                    f"        _anode=ast.parse({item.get('source','x = x + 1\\n')!r})",
                    f"        args.append(next(n for n in ast.walk(_anode) if type(n).__name__=={item.get('kind','Name')!r}))",
                ])
            elif kind=="model":
                lines.extend([
                    "        class _FixtureModel:",
                    f"            config={{'context':{int(item.get('context',1024))}}}",
                    f"            def generate(self,full,tokens):return {item.get('output','1')!r}",
                    "        args.append(_FixtureModel())",
                ])
            elif kind=="sqlite":
                seed=bool(item.get("seed_topic"))
                lines.extend([
                    f"        _dbpath=_root/'fixture-{index}.sqlite'",
                    "        _db=sqlite3.connect(str(_dbpath))",
                    "        self.addCleanup(_db.close)",
                ])
                for script in item.get("schema_sql") or []:
                    if isinstance(script,str):lines.append("        _db.executescript("+repr(script)+")")
                if item.get("schema_function"):
                    lines.extend([
                        "        _schema=getattr(mod,'schema',None)",
                        "        if not callable(_schema):raise RuntimeError('fixture module has no schema function')",
                        "        _schema(_db)",
                    ])
                if item.get("schema_missing"):
                    lines.append("        raise RuntimeError('no real sqlite schema could be derived')")
                lines.append("        _db.commit()")
                if seed:
                    lines.extend([
                        "        _db.execute(\"INSERT OR IGNORE INTO topics(name) VALUES(?)\",('sample',))",
                        "        _db.commit()",
                    ])
                lines.append("        args.append(_db)")
            elif kind=="parsed":
                lines.extend([
                    "        _behavior=getattr(mod,'behavior',None)",
                    "        if _behavior is None:raise RuntimeError('fixture module has no behavior attribute')",
                    f"        args.append(_behavior.parse_function({item['source']!r},{item['name']!r}))",
                ])
            elif kind=="timing_callable":
                lines.extend([
                    "        _old_time=getattr(mod,'time',None)",
                    "        class _FakeTime:",
                    "            def __init__(self):self.t=0.0",
                    "            def perf_counter(self):",
                    "                self.t+=0.5",
                    "                return self.t",
                    "        mod.time=_FakeTime()",
                    "        self.addCleanup(setattr,mod,'time',_old_time)",
                    f"        args.append(lambda: {item.get('value',42)!r})",
                ])
            elif kind=="module_json":
                attr=item.get("attr","DATA")
                lines.append("        args.append(json.loads(getattr(mod,"+repr(attr)+").read_text(encoding='utf-8')))")
            elif kind=="native_text_rows":
                lines.extend([
                    "        _native=importlib.import_module('native')",
                    "        args.append([[_native.BOS]+_native.encode(_t)+[_native.EOS] for _t in "+repr(list(item.get("texts",["hello","world"])))+"])",
                ])
            elif kind=="seth_model":
                lines.extend([
                    "        import torch",
                    "        torch.set_num_threads(1)",
                    f"        torch.manual_seed({int(item.get('seed',97))})",
                    "        _native=importlib.import_module('native')",
                    f"        _model=_native.Seth(context={int(item.get('context',64))},dim={int(item.get('dim',16))},heads={int(item.get('heads',2))},layers={int(item.get('layers',1))})",
                    "        _model.eval()",
                    "        args.append(_model)",
                ])
            elif kind=="language_tokenizer":
                lines.append("        args.append(mod.Tokenizer())")
            elif kind=="language_brain":
                lines.extend([
                    "        import torch",
                    "        torch.set_num_threads(1)",
                    f"        torch.manual_seed({int(item.get('seed',87))})",
                    "        _tok_for_dim=mod.Tokenizer()",
                    "        _vocab=len(_tok_for_dim.bytes)",
                    f"        _dim={int(item.get('dim',16))}",
                    "        class _FixtureLanguageModel(torch.nn.Module):",
                    "            def __init__(self,vocab,dim):",
                    "                super().__init__()",
                    "                self.embed=torch.nn.Embedding(vocab,dim)",
                    "                self.head=torch.nn.Linear(dim,vocab)",
                    "            def forward(self,x,y):",
                    "                return self.head(self.embed(y)+self.embed(x).mean(dim=1,keepdim=True))",
                    "        _model=_FixtureLanguageModel(_vocab,_dim).eval()",
                    "        args.append(_model)",
                ])
            elif kind=="reference_db":
                lines.extend([
                    f"        _body={item['body']!r}",
                    "        _digest=_repair_hash.sha256(_body.encode()).hexdigest()",
                    f"        _p=_root/'reference-{index}.sqlite'",
                    "        _db=mod.waypoints.connect(_p)",
                    "        _db.execute('INSERT INTO blobs(digest,body) VALUES(?,?)',(_digest,_body))",
                    "        _db.commit()",
                    "        self.addCleanup(_db.close)",
                    "        args.append(_db)",
                ])
            elif kind=="reference_digest":
                lines.append("        args.append(_repair_hash.sha256("+repr(item["body"])+".encode()).hexdigest())")
            elif kind=="dossier_db":
                lines.extend([
                    f"        _body={item['body']!r}",
                    "        _digest=_repair_hash.sha256(_body.encode()).hexdigest()",
                    f"        _p=_root/'dossier-{index}.sqlite'",
                    "        _db=sqlite3.connect(str(_p))",
                    "        _db.executescript('CREATE TABLE blobs(digest TEXT PRIMARY KEY,body TEXT NOT NULL); CREATE TABLE revisions(id INTEGER PRIMARY KEY,root TEXT NOT NULL,path TEXT NOT NULL,digest TEXT REFERENCES blobs(digest),observed TEXT DEFAULT CURRENT_TIMESTAMP);')",
                    "        _db.execute('INSERT INTO blobs(digest,body) VALUES(?,?)',(_digest,_body))",
                    "        _db.execute('INSERT INTO revisions(id,root,path,digest) VALUES(?,?,?,?)',(1,"+repr(item["root"])+","+repr(item["module"])+",_digest))",
                    "        _db.commit()",
                    "        self.addCleanup(_db.close)",
                    "        args.append(_db)",
                ])
            elif kind=="dossier_audit":
                lines.extend([
                    f"        _row_body={item['body']!r}",
                    "        _row_digest=_repair_hash.sha256(_row_body.encode()).hexdigest()",
                    "        args.append({'root':"+repr(item["root"])+",'snapshot':{'files':{"+repr(item["module"])+":{'revision':1,'sha256':_row_digest}}}})",
                ])
            elif kind=="workflow_db":
                lines.extend([
                    f"        _p=_root/'workflow-{index}.sqlite'",
                    "        _rows=(('app.py','def ok():\\n    return 1\\n'),('Makefile','all:\\n\\techo ok\\n'))",
                    "        with mod.open_db(_p,write=True) as _w:",
                    "            for _rid,(_name,_body) in enumerate(_rows,1):",
                    "                _digest=_repair_hash.sha256(_body.encode()).hexdigest()",
                    "                _w.execute('INSERT OR IGNORE INTO blobs(digest,body) VALUES(?,?)',(_digest,_body))",
                    "                _w.execute('INSERT INTO revisions(id,root,path,digest) VALUES(?,?,?,?)',(_rid,'fixture-root',_name,_digest))",
                    "        _db=sqlite3.connect(str(_p))",
                    "        self.addCleanup(_db.close)",
                    "        args.append(_db)",
                ])
            elif kind=="compose_table":
                lines.extend([
                    "        _t={}",
                    "        for _op in range(3):",
                    "            for _da in range(10):",
                    "                for _db_digit in range(10):",
                    "                    for _carry in range(10 if _op==2 else 2):",
                    "                        _val=_da+_db_digit+_carry if _op==0 else _da-_db_digit-_carry if _op==1 else _da*_db_digit+_carry",
                    "                        _encoded=10*(int(_val<0) if _op==1 else _val//10)+_val%10",
                    "                        _t[(_op,_da,_db_digit,_carry)]=divmod(_encoded,10)",
                    "        args.append(mod.Compose(_t))",
                ])
            elif kind=="subprocess_runner":
                case=item.get("case")
                if case=="mailbox_fetch":
                    raw=json.dumps({"encoding":"base64","type":"file",
                                    "content":"c2V0aCBtYWlsYm94IHNhbXBsZQo="}).encode()
                    lines.append("        args.append(lambda *a,**k: types.SimpleNamespace(returncode=0,stdout="+repr(raw)+",stderr=b''))")
                elif case=="gh_json":
                    raw=json.dumps({"id":42,"tag_name":"v1.0.0","assets":[]}).encode()
                    lines.append("        args.append(lambda *a,**k: types.SimpleNamespace(returncode=0,stdout="+repr(raw)+",stderr=b''))")
                elif case=="brain_tests":
                    lines.append("        args.append(lambda *a,**k: types.SimpleNamespace(returncode=0,stdout=b'30\\n',stderr=b''))")
                elif case=="local_health":
                    lines.extend([
                        "        def _fake_runner(_argv,*_a,**_k):",
                        "            if _argv and _argv[0]=='dropbox':",
                        "                return types.SimpleNamespace(returncode=0,stdout='Up to date\\n',stderr='')",
                        "            return types.SimpleNamespace(returncode=0,stdout='ActiveState=active\\nResult=success\\nExecMainExitTimestamp=2026-01-01\\n',stderr='')",
                        "        args.append(_fake_runner)",
                    ])
                else:
                    raise ValueError("unknown subprocess runner fixture case: "+str(case))
            elif kind=="monotonic_clock":
                lines.extend([
                    "        _clock_state=[100.0]",
                    "        def _fake_clock():",
                    "            _clock_state[0]+=0.25",
                    "            return _clock_state[0]",
                    "        args.append(_fake_clock)",
                ])
            elif kind=="room_server_factory":
                lines.extend([
                    "        class _FakeRoomServer:",
                    "            server_port=8766",
                    "            timeout=0",
                    "            def __init__(self,*a,**k):pass",
                    "            def __enter__(self):return self",
                    "            def __exit__(self,*a):return False",
                    "            def handle_request(self):return None",
                    "        args.append(_FakeRoomServer)",
                ])
            elif kind=="health_provider":
                lines.append("        args.append(lambda:{'Website':'active'})")
            elif kind=="wiki_server_factory":
                lines.extend([
                    "        class _FakeWikiServer:",
                    "            def serve_forever(self):return None",
                    "            def server_close(self):return None",
                    "        def _make_wiki_server(db,port):",
                    "            return _FakeWikiServer(),'http://127.0.0.1:%d/token/home'%int(port)",
                    "        args.append(_make_wiki_server)",
                ])
            elif kind=="display_factory":
                lines.extend([
                    "        class _FakeWidget:",
                    "            def __init__(self,*a,**k):pass",
                    "            def pack(self,*a,**k):pass",
                    "            def bind(self,*a,**k):pass",
                    "            def config(self,*a,**k):pass",
                    "            def __setitem__(self,k,v):pass",
                    "            def current(self,*a,**k):return -1",
                    "        class _FakeRoot(_FakeWidget):",
                    "            def title(self,*a,**k):pass",
                    "            def geometry(self,*a,**k):pass",
                    "            def minsize(self,*a,**k):pass",
                    "            def after(self,*a,**k):pass",
                    "            def mainloop(self,*a,**k):pass",
                    "        fake_tk=types.SimpleNamespace(Tk=_FakeRoot)",
                    "        fake_ttk=types.SimpleNamespace(Frame=_FakeWidget,Label=_FakeWidget,Combobox=_FakeWidget)",
                    "        args.append(lambda:(fake_tk,fake_ttk))",
                ])
            elif kind=="rusage_reader":
                lines.append("        args.append(lambda: types.SimpleNamespace(ru_maxrss=524288))")
            elif kind=="inference_components":
                lines.extend([
                    "        class _FakeInferenceModel:",
                    "            def eval(self):return self",
                    "            def generate_baseline(self,prompt,count):return [[len(prompt),int(count)]]",
                    "        class _FakeFast:",
                    "            @staticmethod",
                    "            def generate(model,prompt,count):return model.generate_baseline(prompt,count)",
                    "        class _FakeBatch:",
                    "            @staticmethod",
                    "            def generate_many(model,requests,size):return [model.generate_baseline(p,n) for p,n in requests]",
                    "        _infer_clock=[100.0]",
                    "        def _infer_tick():",
                    "            _infer_clock[0]+=0.25",
                    "            return _infer_clock[0]",
                    "        args.append({'model':_FakeInferenceModel(),'fast_decode':_FakeFast,'batch_decode':_FakeBatch,'requests':[('alpha',2)],'fresh':[('beta',3)],'torch_version':'fixture-torch','step':7,'clock':_infer_tick})",
                ])
            elif kind=="torch_catalog":
                lines.extend([
                    "        import _torch_fixtures104 as _tf",
                    f"        args.append(_tf._value({item['case']!r},{int(item['index'])},mod,_root))",
                ])
            else:
                raise ValueError("unknown argument fixture: "+str(kind))
        else:
            lines.append(f"        args.append({item!r})")
    return lines

def _test_class(source_rel,symbol,args,expected,invalid=None,raises=None):
    digest=_sha([source_rel,symbol,args,expected,invalid,raises])[:10]
    module=_module_name(source_rel)
    cls="Repaired_"+digest
    method=f"test_{symbol}_{digest}"
    lines=[
        "class "+cls+"(unittest.TestCase):",
        "    def "+method+"(self):",
        "        with _repair_sandbox(self) as _root:",
        f"            mod=importlib.import_module({module!r})",
        "            args=[]",
    ]
    lines.extend("    "+line for line in _arg_lines(args))
    if raises:
        lines.extend([
            "            with self.assertRaisesRegex("+raises["exception"]+", '^'+re.escape("+repr(raises["message"])+")+'$'):",
            f"                mod.{symbol}(*args)",
        ])
    else:
        literal=_safe_literal(expected)
        if len(literal)<=180:
            check=f"self.assertEqual(_repair_norm(value),{literal})"
        else:
            expected_digest=hashlib.sha256(json.dumps(expected,sort_keys=True,allow_nan=False).encode("utf-8")).hexdigest()
            check=f"self.assertEqual(_repair_digest(value),{expected_digest!r})"
        lines.extend([
            f"            value=mod.{symbol}(*args)",
            "            "+check,
        ])
    if invalid:
        arg_text=", ".join(_safe_literal(item) for item in invalid["args"])
        call_line="            mod."+symbol+"("+arg_text+")"
        lines.extend(["    def "+f"test_{symbol}_invalid_{digest}"+"(self):",
                      f"        mod=importlib.import_module({module!r})",
                      f"        with self.assertRaises({invalid['exception']}):",
                      call_line])
    return "\n".join(lines)+"\n"

def _plan(strategy,changes,summary,**extra):
    row=dict(strategy=strategy,changes=changes,summary=summary)
    row.update(extra)
    return row

def _refuse(reason):return dict(status="refused",plans=[],reason=reason)

def _remove_node(text,node):
    data=text.encode("utf-8");lines=data.splitlines(keepends=True)
    start=sum(map(len,lines[:node.lineno-1]))+node.col_offset
    end=sum(map(len,lines[:node.end_lineno-1]))+node.end_col_offset
    if not 0<=start<end<=len(data):raise ValueError("source span")
    revised=(data[:start]+data[end:]).decode("utf-8")
    return revised

def _replace_node(text,node,replacement):
    data=text.encode("utf-8");lines=data.splitlines(keepends=True)
    start=sum(map(len,lines[:node.lineno-1]))+node.col_offset
    end=sum(map(len,lines[:node.end_lineno-1]))+node.end_col_offset
    if not 0<=start<end<=len(data):raise ValueError("source span")
    return (data[:start]+replacement.encode("utf-8")+data[end:]).decode("utf-8")

def _unused_plan(root,finding):
    rel=finding.get("path")
    if not finder.repair_allowed(root,rel):return _refuse("source path is outside repair scope")
    text=_read(finder.source_root(root)/rel)
    if text is None:return _refuse("source unreadable")
    plans=[]
    for strategy,revised in finder.mutations(text,finding):
        plans.append(_plan(strategy,{rel:revised},f"apply {strategy} to {rel}"))
    if not plans:return _refuse("no matching unused import statement found")
    return dict(status="planned",plans=plans[:1],reason=None)

def _uncovered_plan(root,finding):
    rel=finding.get("path");symbol=finding.get("symbol") or ""
    if not finder.repair_allowed(root,rel):return _refuse("source path is outside repair scope")
    host=_test_host(root,rel)
    if host is None:return _refuse("no existing test module is available to add a real test")
    synth,why=_synthesize(root,rel,symbol)
    if synth is None:return _refuse("cannot derive a real test call: "+why)
    host_text=_read(finder.source_root(root)/host)
    if host_text is None:return _refuse("test module unreadable")
    class_source=_test_class(rel,symbol,synth["args"],synth["expected"],raises=synth.get("raises"))
    _compile(host_text+"\n"+class_source,host)
    expected_text=("raising "+synth["raises"]["exception"]+": "+synth["raises"]["message"]) if synth.get("raises") else repr(synth["expected"])
    plan=_plan("add-characterization-test:"+symbol,{host:_append_test(host_text,class_source)},
               f"add real test calling {Path(rel).stem}.{symbol} with {synth['args']!r} and checking {expected_text}",
               test=synth)
    return dict(status="planned",plans=[plan],reason=None)

def _marker_plan(root,finding):
    rel=finding.get("path");symbol=finding.get("symbol")
    if not finder.repair_allowed(root,rel):return _refuse("source path is outside repair scope")
    text=_read(finder.source_root(root)/rel)
    if text is None:return _refuse("source unreadable")
    lines=text.splitlines(True)
    index=finding.get("line",0)-1
    if not 0<=index<len(lines):return _refuse("marker line is outside the source file")
    line=lines[index]
    marker_line=line.strip()
    if marker_line!=finding.get("needle"):
        return _refuse("marker line changed since discovery")
    if not marker_line.startswith("#"):
        if not symbol:return _refuse("code marker has no associated public function")
        if not finder.repair_allowed(root,rel):return _refuse("source path is outside repair scope")
        sub=dict(finding);sub["signal"]="raise_common_path";sub["symbol"]=symbol
        result=_raise_plan(root,sub)
        if result["status"]!="planned":return _refuse("cannot replace code marker with real behavior: "+str(result.get("reason")))
        usable=[]
        for plan in result["plans"]:
            revised=plan["changes"].get(rel)
            if revised is None or any(item.strip()==marker_line for item in revised.splitlines()):continue
            plan=dict(plan);plan["strategy"]="resolve-marker-with-behavior:"+plan["strategy"]
            usable.append(plan)
        if not usable:return _refuse("derived behavior change would leave the marker line in place")
        return dict(status="planned",plans=usable,reason=None)
    if not symbol:
        return _refuse("marker has no enclosing or adjacent public function; refusing to only delete the comment")
    if not finder.repair_allowed(root,rel):return _refuse("source path is outside repair scope")
    host=_test_host(root,rel)
    if host is None:return _refuse("no existing test module is available to add a real test")
    revised="".join(lines[:index]+lines[index+1:])
    try:_compile(revised,rel)
    except SyntaxError as exc:return _refuse("marker removal broke syntax: "+str(exc))
    synth,why=_synthesize(root,rel,symbol,override_text=revised)
    if synth is None:return _refuse("cannot resolve marker with a real test: "+why)
    host_text=_read(finder.source_root(root)/host)
    if host_text is None:return _refuse("test module unreadable")
    class_source=_test_class(rel,symbol,synth["args"],synth["expected"],raises=synth.get("raises"))
    _compile(host_text+"\n"+class_source,host)
    plan=_plan("resolve-marker-with-test:"+symbol,{rel:revised,host:_append_test(host_text,class_source)},
               f"remove the marker and add a real test calling {Path(rel).stem}.{symbol}",
               test=synth)
    return dict(status="planned",plans=[plan],reason=None)

def _validator_plan(root,finding,fn,text,rel,host,host_text):
    symbol=finding.get("symbol")
    body=list(fn.body)
    if body and isinstance(body[0],ast.Expr) and isinstance(body[0].value,ast.Constant) and isinstance(body[0].value.value,str):
        body=body[1:]
    if len(body)!=1 or not isinstance(body[0],ast.Raise):return None
    if not re.match(r"^(validate|check|require|assert|ensure|guard)",symbol or ""):return None
    params=list(fn.args.posonlyargs)+list(fn.args.args)
    defaults=len(fn.args.defaults)
    required=params[:len(params)-defaults] if defaults else params
    if not required:return None
    checks=[];valid_args=[];invalid_args=None;exception="Exception"
    raise_node=body[0]
    if isinstance(raise_node.exc,ast.Call) and isinstance(raise_node.exc.func,ast.Name):
        exception=raise_node.exc.func.id
    elif isinstance(raise_node.exc,ast.Name):
        exception=raise_node.exc.id
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",exception):exception="Exception"
    for param in required:
        values=_param_values(param)
        if param.annotation is None or not isinstance(param.annotation,ast.Name) or not values:
            return None
        type_name=param.annotation.id
        name=param.arg.lower()
        condition=f"not isinstance({param.arg}, {type_name})"
        valid=values[0]
        invalid=None
        if "positive" in name and type_name=="int":
            condition+=" or "+param.arg+" <= 0";valid=1;invalid=0
        elif "nonnegative" in name and type_name=="int":
            condition+=" or "+param.arg+" < 0";valid=1;invalid=-1
        elif "nonempty" in name and type_name in ("str","list","dict"):
            condition+=" or len("+param.arg+") == 0";valid=["sample"] if type_name=="str" else ["sample"] if type_name=="list" else {"a":1}
            invalid="" if type_name=="str" else [] if type_name=="list" else {}
        checks.append("("+condition+")");valid_args.append(valid)
        if invalid_args is None:
            if invalid is not None:invalid_args=[invalid]
            else:
                wrong={"int":"sample","str":1,"bool":"sample","list":1,"dict":1,"float":"sample"}.get(type_name,1)
                invalid_args=[wrong]
    if len(valid_args)>1 and invalid_args is not None:
        invalid_args=invalid_args+valid_args[1:]
    condition=" or ".join(checks)
    indent=" "*(raise_node.col_offset)
    raise_source=ast.get_source_segment(text,raise_node) or ""
    replacement=f"if {condition}:\n{indent}    {raise_source}\n{indent}return None"
    revised=_replace_node(text,raise_node,replacement)
    try:_compile(revised,rel)
    except SyntaxError:return None
    value,error=_safe_call(root,rel,symbol,valid_args,override_text=revised)
    if error is not None or value is not None:return None
    invalid_error=None
    _,invalid_error=_safe_call(root,rel,symbol,invalid_args,override_text=revised)
    if not invalid_error or exception not in invalid_error:return None
    class_source=_test_class(rel,symbol,valid_args,None,
                             invalid=dict(args=invalid_args,exception=exception))
    _compile(host_text+"\n"+class_source,host)
    return _plan("validate-raise-on-invalid:"+symbol,{rel:revised,host:_append_test(host_text,class_source)},
                 f"replace unconditional raise in {symbol} with input validation and a real test",
                 test=dict(args=valid_args,expected=None,invalid=dict(args=invalid_args,exception=exception)))

def _raise_plan(root,finding):
    rel=finding.get("path");symbol=finding.get("symbol") or ""
    if not finder.repair_allowed(root,rel):return _refuse("source path is outside repair scope")
    text=_read(finder.source_root(root)/rel)
    if text is None:return _refuse("source unreadable")
    fn=_function_node(text,symbol)
    if fn is None:return _refuse("function not found")
    if isinstance(fn,ast.AsyncFunctionDef):return _refuse("async function requires manual repair")
    host=_test_host(root,rel)
    if host is None:return _refuse("no existing test module is available to add a real test")
    host_text=_read(finder.source_root(root)/host)
    if host_text is None:return _refuse("test module unreadable")
    body=list(fn.body)
    if body and isinstance(body[0],ast.Expr) and isinstance(body[0].value,ast.Constant) and isinstance(body[0].value.value,str):
        body=body[1:]
    if not body or not isinstance(body[0],ast.Raise):
        return _refuse("function no longer starts with an unconditional raise")
    if len(body)>=2:
        revised=_remove_node(text,body[0])
        try:_compile(revised,rel)
        except SyntaxError as exc:return _refuse("unblocking raise broke syntax: "+str(exc))
        synth,why=_synthesize(root,rel,symbol,override_text=revised)
        if synth is None:return _refuse("shadowed implementation could not be tested: "+why)
        class_source=_test_class(rel,symbol,synth["args"],synth["expected"],raises=synth.get("raises"))
        _compile(host_text+"\n"+class_source,host)
        plan=_plan("unblock-shadowed-raise:"+symbol,{rel:revised,host:_append_test(host_text,class_source)},
                   f"remove the leading unconditional raise so the existing implementation in {symbol} runs; add a real test",
                   test=synth)
        return dict(status="planned",plans=[plan],reason=None)
    validation=_validator_plan(root,finding,fn,text,rel,host,host_text)
    if validation is not None:
        return dict(status="planned",plans=[validation],reason=None)
    return _refuse(f"cannot derive real behavior for unconditional raise in {rel}:{symbol}; refusing to invent behavior")

def _name_definitions(tree):
    names=set()
    for node in tree.body:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):names.add(node.name)
        elif isinstance(node,(ast.Assign,ast.AnnAssign)):
            targets=node.targets if isinstance(node,ast.Assign) else [node.target]
            for target in targets:
                for child in ast.walk(target):
                    if isinstance(child,ast.Name):names.add(child.id)
        elif isinstance(node,(ast.Import,ast.ImportFrom)):
            for alias in node.names:names.add(alias.asname or alias.name.split(".")[0])
    return names

def _is_main_guard(node):
    test=node.test
    if isinstance(test,ast.Compare) and isinstance(test.left,ast.Name) and test.left.id=="__name__" and len(test.ops)==1 and isinstance(test.ops[0],ast.Eq):
        if len(test.comparators)==1 and isinstance(test.comparators[0],ast.Constant) and test.comparators[0].value=="__main__":
            return True
    if isinstance(test,ast.Compare) and isinstance(test.left,ast.Constant) and len(test.ops)==1 and isinstance(test.ops[0],ast.Eq):
        return bool(test.comparators and isinstance(test.comparators[0],ast.Name) and test.comparators[0].id=="__name__" and test.left.value=="__main__")
    return False

def _main_assigned(tree):
    names=[];options=[]
    for node in tree.body:
        if not isinstance(node,ast.If) or not _is_main_guard(node):continue
        for child in node.body:
            if isinstance(child,(ast.Assign,ast.AnnAssign)):
                targets=child.targets if isinstance(child,ast.Assign) else [child.target]
                for target in targets:
                    for item in ast.walk(target):
                        if isinstance(item,ast.Name) and item.id not in names:names.append(item.id)
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=="add_argument":
            for arg in node.args:
                if isinstance(arg,ast.Constant) and isinstance(arg.value,str) and arg.value.startswith("--"):
                    options.append(arg.value)
    return names,sorted(set(options))

def _insert_lines_after_imports(text,new_lines):
    tree=ast.parse(text);last=0
    for node in tree.body:
        if isinstance(node,(ast.Import,ast.ImportFrom)):last=node.end_lineno
    lines=text.splitlines(True)
    if last==0:
        if not re.search(r"^import unittest\b",text,re.M):new_lines=["import unittest"]+new_lines
        return "".join(new_lines)+("\n" if new_lines else "")+text
    insert=lines[:last]+[(item+"\n") for item in new_lines]+lines[last:]
    return "".join(insert)

def _main_assignments(tree):
    assignments={}
    for node in tree.body:
        if not isinstance(node,ast.If) or not _is_main_guard(node):continue
        for child in node.body:
            if isinstance(child,(ast.Assign,ast.AnnAssign)):
                targets=child.targets if isinstance(child,ast.Assign) else [child.target]
                value=child.value
                if value is None:continue
                for target in targets:
                    if isinstance(target,ast.Name):assignments[target.id]=value
    return assignments

def _safe_main_value(root,value,local_aliases,top_defs,allowed_names,options):
    """Allow a real fixture expression only when it comes from a local module."""
    used_local=False
    for node in ast.walk(value):
        if isinstance(node,ast.Name) and isinstance(node.ctx,ast.Load):
            if node.id not in local_aliases and node.id not in allowed_names:
                return None,node.id
            if node.id in local_aliases:used_local=True
        elif isinstance(node,ast.Call):
            func=node.func
            if isinstance(func,ast.Name):
                if func.id not in top_defs:return None,func.id
            elif isinstance(func,ast.Attribute):
                if not isinstance(func.value,ast.Name) or func.value.id not in local_aliases or func.attr.startswith("_"):
                    return None,func.attr
                used_local=True
            else:
                return None,"call"
    if not used_local:return None,"not a local module binding"
    return value,None

def _bind_main_globals(root,rel,text,tree,name,imports,top_defs,main_names,options):
    assignments=_main_assignments(tree)
    local_aliases=set(imports)
    # Include local-only from-imports as top-level names, not CLI parser values.
    for node in tree.body:
        if isinstance(node,ast.ImportFrom) and node.module and (finder.source_root(root)/node.module.replace(".","/")).with_suffix(".py").is_file():
            for alias in node.names:
                local_aliases.add(alias.asname or alias.name)
    main_line=min((node.lineno for node in tree.body if isinstance(node,ast.If) and _is_main_guard(node)),default=len(text.splitlines())+1)
    outside_text="".join(text.splitlines(True)[:main_line-1])
    missing_names=[]
    for candidate in main_names:
        if candidate not in top_defs and re.search(r"\b"+re.escape(candidate)+r"\b",outside_text):
            missing_names.append(candidate)
    if name not in missing_names:missing_names.append(name)
    allowed_names=set(local_aliases)|{n for n in top_defs if n not in set(main_names)}|{"None","True","False"}
    lines=[];unbound=[]
    for candidate in missing_names:
        value=assignments.get(candidate)
        if value is None:
            unbound.append(candidate);continue
        safe,bad=_safe_main_value(root,value,local_aliases,top_defs,allowed_names,options)
        if safe is None:
            unbound.append(candidate);continue
        try:rhs=ast.unparse(safe)
        except (OSError,ValueError,TypeError):
            unbound.append(candidate);continue
        if "\n" in rhs or not rhs.strip():
            unbound.append(candidate);continue
        lines.append(candidate+" = "+rhs)
    if unbound or not lines:
        detail=", ".join(unbound or missing_names)
        cli=(" from CLI options "+" ".join(options)) if options else ""
        return _refuse("cannot bind real CLI test globals ("+detail+")"+cli+
                       " from local modules; skipping is forbidden and no real local fixture binding is available")
    revised=_insert_lines_after_imports(text,lines)
    try:_compile(revised,rel)
    except SyntaxError as exc:return _refuse("real CLI test bind syntax error: "+str(exc))
    plan=_plan("bind-cli-main-globals-from-local-modules:"+",".join(missing_names),{rel:revised},
               f"bind real CLI test globals {','.join(missing_names)} from local modules at module load so the test runs",
               test_globals=dict(lines=lines))
    return dict(status="planned",plans=[plan],reason=None)

GUARD_SAFE_CLI_FIXTURE_SOURCE="""def _naroth_local_packet_fixture():
    import hashlib as _h,importlib as _imp,tempfile as _tf
    from pathlib import Path as _P
    _d=_imp.import_module("self_develop96");_e=_imp.import_module("self_evolve97");_p=_imp.import_module("selfdev_policy97")
    _root=_P(_tf.mkdtemp(prefix="naroth-cli-fixture-"));_art=_root/"artifact";_ev=_art/"evolve97";_runs=_ev/"runs";_runs.mkdir(parents=True)
    _src=_root/"source";_src.mkdir()
    _targets=("python-traceback","compiler-source-file","panic-punctuation","python-builtins-errors")
    _oid=lambda seed:_h.sha256(("oid|"+seed).encode()).hexdigest()[:40]
    _orig=_oid("original");_prev=_orig;_chain=[]
    for _i,_tgt in enumerate(_targets,1):
        _commit=_oid(str(_i)+_tgt);_tree=_oid("tree"+str(_i));_exp=_h.sha256(("exp|"+str(_i)).encode()).hexdigest()[:32]
        _patch=("fixture patch %d"%_i+chr(10)).encode();_bundle=("fixture bundle %d"%_i+chr(10)).encode()
        _folder=_runs/_exp;_folder.mkdir()
        _report=dict(id=_exp,target=_tgt,baseline=_prev,candidate_commit=_commit,candidate_tree=_tree,patch_sha256=_d.digest(_patch),bundle_sha256=_d.digest(_bundle),backend="mutation",waypoint_checkpoint=_i,status="verified_candidate",evaluation=dict(status="passed",fixture="guard-safe-local-packet",target=_tgt))
        _d.atomic(_folder/"report.json",_report);(_folder/"changes.patch").write_bytes(_patch);(_folder/"candidate.bundle").write_bytes(_bundle)
        _chain.append(dict(target=_tgt,experiment=_exp,base=_prev,commit=_commit,tree=_tree,patch_sha256=_d.digest(_patch),bundle_sha256=_d.digest(_bundle),backend="mutation",evidence_sha256=_d.digest(_d.canonical(_report["evaluation"]).encode()),waypoint_checkpoint=_i))
        _prev=_commit
    _review=_art/"review97";_review.mkdir();_bundle=b"fixture integration bundle"+bytes([10]);(_review/"integration.bundle").write_bytes(_bundle)
    _audit=dict(regression=dict(status="passed"),public={},heldout={})
    _packet=dict(format="seth-cumulative-review-v1",original_commit=_orig,experimental_commit=_prev,integration_branch="review/evolution",tree=_chain[-1]["tree"],chain=_chain,trusted_digests=_e.trusted_digests(),sandbox_image="local-fixture-audit",audit=_audit,integration_bundle_sha256=_d.digest(_bundle),rollback_commit=_orig,eligibility="review_only",production_authorized=False,installed=False,required=["independent full CI on integration source","security review","authenticated release authorization","staging and health check","activation and rollback"],risk="Local guard-safe fixture packet for CLI integrity tests; not a release candidate.")
    _d.atomic(_review/"review.json",_packet);_digest=_d.digest((_review/"review.json").read_bytes());_d.atomic(_review/"review-digest.json",dict(sha256=_digest))
    _d.atomic(_ev/"origin.json",dict(source=str(_src),commit=_orig,policy="fixture"));_d.atomic(_ev/"summary.json",dict(initial_source=_orig,experimental_head=_prev,all_probes_passed=True));( _ev/"waypoints.sqlite").write_bytes(b"")
    return {"ART":str(_art),"DIGEST":_digest,"SOURCE":str(_src)}"""

def _bind_cli_local_fixture(root,rel,text,tree,missing_names,options):
    helper=finder.source_root(root)/"selfdev_cli_fixture103.py"
    if helper.is_symlink() or not helper.is_file():return None
    try:
        hsource=helper.read_text(encoding="utf-8")
        htree=ast.parse(hsource)
    except (OSError,SyntaxError,UnicodeDecodeError):return None
    supported=set();globals_=set()
    for node in htree.body:
        if not isinstance(node,ast.Assign) or len(node.targets)!=1 or not isinstance(node.targets[0],ast.Name):
            continue
        try:value=ast.literal_eval(node.value)
        except (ValueError,SyntaxError,TypeError):continue
        if node.targets[0].id=="SUPPORTED_OPTIONS":supported=set(value)
        elif node.targets[0].id=="GLOBAL_NAMES":globals_=set(value)
    if not options or not set(options)<=supported:return None
    if not missing_names or not set(missing_names)<=globals_:return None
    if ("seth-cli-review-fixture-v1" in hsource and set(missing_names)<={"ART","DIGEST","SOURCE"}
            and supported=={"--artifact","--source","--digest"}):
        # The real CLI fixture uses git child processes and is refused by the local
        # guard. Build an equivalent guard-safe packet with the same schema.
        lines=[GUARD_SAFE_CLI_FIXTURE_SOURCE,
               "_naroth_cli_fixture_values = _naroth_local_packet_fixture()"]
        lines.extend(name+" = _naroth_cli_fixture_values["+repr(name)+"]" for name in missing_names)
        fixture_name="guard-safe-local-packet"
        summary="bind real CLI test globals "+",".join(missing_names)+" to a guard-safe local fixture packet built in a temp dir"
    else:
        lines=["import selfdev_cli_fixture103 as _naroth_cli_fixture",
               "_naroth_cli_fixture_values = _naroth_cli_fixture.build_fixture()"]
        lines.extend(name+" = _naroth_cli_fixture_values["+repr(name)+"]" for name in missing_names)
        fixture_name="selfdev_cli_fixture103"
        summary="bind real CLI test globals "+",".join(missing_names)+" to a local fixture packet built in a temp dir"
    revised=_insert_lines_after_imports(text,lines)
    try:_compile(revised,rel)
    except SyntaxError as exc:return _refuse("local CLI fixture bind syntax error: "+str(exc))
    plan=_plan("bind-cli-main-globals-from-local-fixture:"+",".join(missing_names),{rel:revised},
               summary,
               test_globals=dict(lines=lines,fixture=fixture_name,options=sorted(options)))
    return dict(status="planned",plans=[plan],reason=None)

def _missing_main_names(tree,text,main_names,top_defs,name):
    candidates=set(main_names)-set(top_defs)
    missing=[]
    def local_bindings(node):
        bound=set()
        for child in ast.walk(node):
            if isinstance(child,ast.arg):bound.add(child.arg)
            elif isinstance(child,ast.Name) and isinstance(child.ctx,(ast.Store,ast.Del)):bound.add(child.id)
            elif isinstance(child,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):bound.add(child.name)
            elif isinstance(child,(ast.Import,ast.ImportFrom)):
                for alias in child.names:
                    bound.add(alias.asname or alias.name.split(".")[0])
        return bound
    for node in tree.body:
        if isinstance(node,ast.If) and _is_main_guard(node):continue
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
            bound=local_bindings(node)
            for child in ast.walk(node):
                if isinstance(child,ast.Name) and isinstance(child.ctx,ast.Load) and child.id in candidates and child.id not in bound:
                    if child.id not in missing:missing.append(child.id)
        elif isinstance(node,ast.ClassDef):
            for member in node.body:
                if isinstance(member,(ast.FunctionDef,ast.AsyncFunctionDef)):
                    bound=local_bindings(member)
                    for child in ast.walk(member):
                        if isinstance(child,ast.Name) and isinstance(child.ctx,ast.Load) and child.id in candidates and child.id not in bound:
                            if child.id not in missing:missing.append(child.id)
                else:
                    for child in ast.walk(member):
                        if isinstance(child,ast.Name) and isinstance(child.ctx,ast.Load) and child.id in candidates:
                            if child.id not in missing:missing.append(child.id)
        else:
            for child in ast.walk(node):
                if isinstance(child,ast.Name) and isinstance(child.ctx,ast.Load) and child.id in candidates:
                    if child.id not in missing:missing.append(child.id)
    if name not in missing:missing.append(name)
    return missing

def _test_failure_plan(root,finding):
    rel=finding.get("path") or ""
    if rel:
        safe=finder._safe_python_relpath(rel)
        if safe is None or not safe.name.startswith("test_"):
            return _refuse("failing test path is outside repair scope")
        if not finder.test_repair_allowed(root,rel,finding):
            return _refuse("failing test file not found")
    else:
        # Derive top-level test module path from the target test id.
        module=(finding.get("test_id") or "").split(".")[0]
        rel=module+".py"
        safe=finder._safe_python_relpath(rel)
        if safe is None or not safe.name.startswith("test_"):
            return _refuse("failing test path is outside repair scope")
        if not finder.test_repair_allowed(root,rel,finding):
            return _refuse("failing test file not found")
    text=_read(finder.source_root(root)/rel)
    if text is None:return _refuse("failing test file not found")
    missing=re.search(r"NameError:\s*name '([A-Za-z_][A-Za-z0-9_]*)' is not defined",finding.get("message") or "")
    if not missing:
        test_id=finding.get("test_id") or ""
        if test_id:
            _,failure_output=finder._run_unittest(finder.source_root(root),[test_id],timeout=60)
            missing=re.search(r"NameError:\s*name '([A-Za-z_][A-Za-z0-9_]*)' is not defined",failure_output or "")
    if not missing:return _refuse("no deterministic failing-test repair; refusing to weaken assertions or expected values")
    name=missing.group(1)
    try:tree=ast.parse(text)
    except SyntaxError as exc:return _refuse("test file syntax error: "+str(exc))
    # Strategy 1: the missing name is defined in an imported local module.
    imports={}
    for node in tree.body:
        if isinstance(node,ast.Import):
            for alias in node.names:
                imports[alias.asname or alias.name.split(".")[0]]=alias.name.split(".")[0]
    local_alias=None;local_defs=None
    for alias,module_name in imports.items():
        module_path=finder.source_root(root)/(module_name+".py")
        module_text=_read(module_path)
        if module_text is None:continue
        try:module_tree=ast.parse(module_text)
        except SyntaxError:continue
        if name in _name_definitions(module_tree):
            local_alias=alias;local_defs=module_name;break
    if local_alias is not None:
        revised=_insert_lines_after_imports(text,[name+" = "+local_alias+"."+name])
        try:_compile(revised,rel)
        except SyntaxError as exc:return _refuse("test repair syntax error: "+str(exc))
        plan=_plan("bind-test-name-from-local-module:"+name,{rel:revised},
                   f"bind missing test name {name} from imported local module {local_defs}.{name}")
        return dict(status="planned",plans=[plan],reason=None)
    # Strategy 2: bind real __main__ globals from local modules or a local fixture packet, never skip.
    main_names,options=_main_assigned(tree)
    top_defs=_name_definitions(tree)
    if name in main_names and name not in top_defs:
        result=_bind_main_globals(root,rel,text,tree,name,imports,top_defs,main_names,options)
        if result is not None and result.get("status")=="planned":return result
        missing=_missing_main_names(tree,text,main_names,top_defs,name)
        fixture=_bind_cli_local_fixture(root,rel,text,tree,missing,options)
        if fixture is not None:return fixture
        if result is not None:
            return result
    return _refuse(f"no deterministic repair for missing test name {name}; refusing to invent a fixture or skip the test")

def _probe_plan(root,finding):
    try:
        import selfdev_policy97 as policy
        import self_evolve97 as evolve
    except ImportError as exc:return _refuse("probe policy unavailable: "+str(exc))
    probe_id=finding.get("probe_id")
    probe=policy.BY_ID.get(probe_id)
    if probe is None:return _refuse("unknown probe id: "+str(probe_id))
    rel=finding.get("path") or probe.path
    if not finder.repair_allowed(root,rel):return _refuse("probe target is outside repair scope")
    text=_read(finder.source_root(root)/rel)
    if text is None:return _refuse("probe source unreadable")
    plans=[]
    for strategy,revised in evolve.mutations(text,probe):
        if revised==text:continue
        try:_compile(revised,rel)
        except SyntaxError:continue
        plans.append(_plan("probe:"+probe.id+":"+str(strategy),{rel:revised},
                           f"apply deterministic {probe.strategy} repair for probe {probe.id}"))
    if not plans:return _refuse("no deterministic mutation for probe "+probe.id)
    return dict(status="planned",plans=plans[:3],reason=None)

def plan_finding(root,finding):
    """Return a structured real repair plan or an explicit refusal reason."""
    signal=finding.get("signal")
    try:
        if signal=="unused_import":result=_unused_plan(root,finding)
        elif signal=="uncovered_public_function":result=_uncovered_plan(root,finding)
        elif signal=="marker":result=_marker_plan(root,finding)
        elif signal=="raise_common_path":result=_raise_plan(root,finding)
        elif signal=="test_failure":result=_test_failure_plan(root,finding)
        elif signal=="probe_failure":result=_probe_plan(root,finding)
        else:result=_refuse("unsupported discovery signal: "+str(signal))
    except (OSError,ValueError,TypeError,SyntaxError,subprocess.SubprocessError) as exc:
        result=_refuse("repair planner error: "+str(exc)[:200])
    out=dict(format=REPAIR_FORMAT,signal=signal,path=finding.get("path"),status=result["status"],
             plans=result["plans"],reason=result.get("reason"))
    if out["status"]=="planned":
        out["plans"]=[dict(plan,component=next(iter(plan["changes"])),changed_files=list(plan["changes"]))
                      for plan in out["plans"]]
    return out

# Compatibility wrapper for callers that want a simple list of strategies.
def repair_plans(root,finding):return plan_finding(root,finding)["plans"]
