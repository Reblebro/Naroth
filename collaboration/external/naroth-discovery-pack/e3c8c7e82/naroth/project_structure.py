"""Static inventory of explicitly selected Python files; no imports or execution."""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import stat

MAX_FILES=40
MAX_BYTES=256*1024
MAX_NODES=16000
MAX_ITEMS=3000
SCOPE=('Static syntactic inventory of selected Python source, not a runtime call graph, '
       'semantic analysis, repair, or correctness proof. Import and call spellings are '
       'observations, not resolved bindings. Only selected files are read. No execution. '
       'Names and relative source locations may be private; review before sharing.')


def read_source(path):
    path=Path(path).expanduser()
    if path.suffix!='.py':
        raise ValueError('select .py source files only')
    fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
    with os.fdopen(fd,'rb') as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size>MAX_BYTES:
            raise ValueError('source must be a regular file, at most 256 KiB')
        data=f.read(MAX_BYTES+1)
        end=os.fstat(f.fileno())
        if len(data)>MAX_BYTES or len(data)!=end.st_size or (st.st_size,st.st_mtime_ns,st.st_ctime_ns)!=(end.st_size,end.st_mtime_ns,end.st_ctime_ns):
            raise ValueError('source changed or exceeded size limit')
    return data


def spelling(expr):
    if isinstance(expr,ast.Name): return expr.id
    if isinstance(expr,ast.Attribute):
        base=spelling(expr.value)
        return base+'.'+expr.attr if base is not None else None
    return None


class Inventory(ast.NodeVisitor):
    def __init__(self):
        self.owners=[]
        self.definitions=[]
        self.imports=[]
        self.calls=[]
    def owner(self): return '.'.join(self.owners) or '<module>'
    def definition(self,node,kind):
        q='.'.join(self.owners+[node.name])
        self.definitions.append(dict(name=q,kind=kind,line=node.lineno,end_line=node.end_lineno))
        # Header expressions are visited in the enclosing context, not the body owner.
        for child in ast.iter_child_nodes(node):
            if child not in node.body: self.visit(child)
        self.owners.append(node.name)
        for child in node.body: self.visit(child)
        self.owners.pop()
    def visit_FunctionDef(self,node): self.definition(node,'function')
    def visit_AsyncFunctionDef(self,node): self.definition(node,'async_function')
    def visit_ClassDef(self,node): self.definition(node,'class')
    def visit_Import(self,node):
        for a in node.names:
            self.imports.append(dict(owner=self.owner(),module=a.name,member=None,alias=a.asname,line=node.lineno,relative_level=0))
    def visit_ImportFrom(self,node):
        for a in node.names:
            self.imports.append(dict(owner=self.owner(),module=node.module or '',member=a.name,alias=a.asname,line=node.lineno,relative_level=node.level))
    def visit_Call(self,node):
        self.calls.append(dict(owner=self.owner(),callee=spelling(node.func),line=node.lineno))
        self.generic_visit(node)


def inventory(data,name):
    digest=hashlib.sha256(data).hexdigest()
    base=dict(name=name,sha256=digest,bytes=len(data))
    try:
        tree=ast.parse(data,filename=name)
        if sum(1 for _ in ast.walk(tree))>MAX_NODES:
            raise ValueError('AST node limit exceeded')
        # Check contextual syntax without executing the compiled object.
        compile(tree,name,'exec',dont_inherit=True)
        v=Inventory(); v.visit(tree)
    except SyntaxError as e:
        return dict(base,status='syntax_error',line=e.lineno,message=e.msg)
    except (RecursionError,ValueError) as e:
        return dict(base,status='unsupported',message=str(e))
    if sum(map(len,(v.definitions,v.imports,v.calls)))>MAX_ITEMS:
        return dict(base,status='unsupported',message='inventory item limit exceeded')
    return dict(base,status='ok',definitions=v.definitions,imports=v.imports,calls=v.calls)


def report(paths):
    if not 1<=len(paths)<=MAX_FILES: raise ValueError('select 1 to 40 .py files')
    names=[Path(p).name for p in paths]
    if len(names)!=len(set(names)): raise ValueError('duplicate basenames; select unambiguous files')
    rows=[inventory(read_source(p),n) for p,n in zip(paths,names)]
    modules={Path(r['name']).stem:r['name'] for r in rows}
    candidates=[]
    for row in rows:
        for imp in row.get('imports',[]):
            if imp['relative_level']==0 and imp['module'] in modules:
                candidates.append(dict(source=row['name'],possible_target=modules[imp['module']],line=imp['line'],module=imp['module']))
    return dict(format='seth-project-structure-v1',release='0.49',scope=SCOPE,
                files=rows,possible_same_name_import_links=candidates,
                totals=dict(files=len(rows),parsed=sum(r['status']=='ok' for r in rows),
                definitions=sum(len(r.get('definitions',[])) for r in rows),imports=sum(len(r.get('imports',[])) for r in rows),
                call_sites=sum(len(r.get('calls',[])) for r in rows)))


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('files',nargs='+',type=Path); a=p.parse_args()
    try: result=report(a.files)
    except (OSError,ValueError) as e: print(json.dumps(dict(status='input_error',error=str(e)))); return 2
    print(json.dumps(result,indent=2)); return 0 if result['totals']['parsed']==len(a.files) else 1

if __name__=='__main__': raise SystemExit(main())
