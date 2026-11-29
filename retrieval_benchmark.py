"""New held-out reference task. Exact AST match, no generated code execution."""
import ast,json,tempfile,argparse
from pathlib import Path
import torch,native,grounded,waypoints
from retrieval_curriculum import build

def score(s,e):
    try:return ast.dump(ast.parse(s,mode='eval'))==ast.dump(ast.parse(e,mode='eval'))
    except (SyntaxError,TypeError):return False

def run(paths):
    torch.set_num_threads(2);cases=[]
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)/'repo';root.mkdir();db=Path(d)/'index.db';examples=[]
        for item in build(48,62397,'check_'):
            ref,header,last=item['text'].splitlines();prompt=header+'\n    return '; expected=last.removeprefix('    return ')
            # Each case gets its own project path, to avoid collisions.
            sub=root/str(len(examples));sub.mkdir();(sub/'reference.py').write_text(ref+'\n');waypoints.index(db,sub);examples.append((sub,prompt,expected))
        for path in paths:
            m,c=native.load(path);rows=[]
            for root,prompt,expected in examples:
                raw=m.generate(prompt,48).splitlines();plain=raw[0].strip() if raw else ''
                res=grounded.complete(m,db,root,prompt,refresh=False)
                actual=res.get('completion');rows.append(dict(prompt=prompt,expected=expected,plain=plain,grounded=actual,plain_match=score(plain,expected),grounded_match=score(actual,expected),status=res['status']))
            cases.append(dict(model=str(path),step=c['step'],total=len(rows),plain=sum(r['plain_match'] for r in rows),grounded=sum(r['grounded_match'] for r in rows),references=sum(r['status']=='experimental_suggestion' for r in rows),cases=rows))
    return cases
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('models',nargs='+',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args();r=run(a.models);a.output.write_text(json.dumps(r,indent=2));print([{k:v for k,v in s.items() if k!='cases'} for s in r])
