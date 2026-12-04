"""Explicit, bounded selection between two original-model coding checkpoints.
The router is deterministic; it does not execute source or learn from user data.
"""
import argparse, ast, json, hashlib
from pathlib import Path
import settings

def route(prompt):
    if not isinstance(prompt,str) or len(prompt.encode('utf-8'))>192:return 'general'
    lines=prompt.splitlines()
    if len(lines)!=3 or lines[2].strip()!='return':return 'general'
    try:
        r=ast.parse(lines[0]);t=ast.parse('\n'.join(lines[1:])+' None')
    except (SyntaxError,ValueError,RecursionError):return 'general'
    if len(r.body)!=1 or len(t.body)!=1:return 'general'
    r,t=r.body[0],t.body[0]
    if not isinstance(r,ast.FunctionDef) or not isinstance(t,ast.FunctionDef) or r.name!=t.name:return 'general'
    for f in (r,t):
        a=f.args
        if f.decorator_list or a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or a.defaults or len(f.body)!=1 or not isinstance(f.body[0],ast.Return):return 'general'
    if len(r.args.args)!=len(t.args.args) or r.body[0].value is None:return 'general'
    e=r.body[0].value
    # Slice bounds are not separate computation steps (e.g. [::-1]).
    if isinstance(e,ast.Subscript) and isinstance(e.slice,ast.Slice):return 'general'
    nodes=list(ast.walk(e));ops=sum(isinstance(n,(ast.BinOp,ast.BoolOp,ast.Compare,ast.IfExp,ast.Call,ast.Subscript)) for n in nodes)
    params=[a.arg for a in r.args.args]
    reversed_args=(isinstance(e,ast.BinOp) and len(params)==2 and isinstance(e.left,ast.Name) and isinstance(e.right,ast.Name) and [e.left.id,e.right.id]==params[::-1])
    constant_binop=isinstance(e,ast.BinOp) and any(isinstance(n,ast.Constant) for n in nodes)
    return 'composition' if ops>=2 or reversed_args or constant_binop else 'general'

class Adaptive:
    def __init__(self,general,specialist):
        self.paths={'general':Path(general),'composition':Path(specialist)};self.models={}
    def model(self,kind):
        if kind not in self.models:
            import native
            before=hashlib.sha256(self.paths[kind].read_bytes()).hexdigest()
            m,c=native.load(self.paths[kind]);after=hashlib.sha256(self.paths[kind].read_bytes()).hexdigest()
            if before!=after:raise RuntimeError('Checkpoint changed while loading')
            m.decode_backend='cached';self.models[kind]=(m,c,before)
        return self.models[kind]
    def complete(self,prompt,tokens=48):
        if type(tokens)!=int or not 1<=tokens<=80:raise ValueError('tokens must be 1–80')
        k=route(prompt);m,c,digest=self.model(k)
        if len(prompt.encode('utf-8'))+1+tokens>m.config['context']:return {'status':'context_limit','route':k,'completion':None,'verified':False}
        raw=m.generate(prompt,tokens);lines=raw.strip().splitlines();completion=lines[0] if lines else ''
        try:ast.parse(completion,mode='eval');valid=True
        except SyntaxError:valid=False
        return {'status':'experimental_suggestion','route':k,'step':c['step'],'model_sha256':digest,'completion':completion,'syntax_valid':valid,'verified':False}

def complete_topic(agent,db,name,prompt,path=None,tokens=48):
    import topic_ground
    ref,reason=topic_ground.select_topic_reference(db,name,prompt,path)
    if ref is None:return {'status':'no_reference','reason':reason,'topic':name,'completion':None,'verified':False}
    result=agent.complete(ref['reference']+'\n'+prompt,tokens)
    return {**result,'topic':name,'evidence':ref,'source_policy':'current indexed topic sources; refresh first'}

def evaluate(general,specialist):
    import torch,intelligence,retrieval_benchmark
    from batch_decode import generate_many
    torch.set_num_threads(2);a=Adaptive(general,specialist);out={}
    for group,items in intelligence.groups(True).items():
        outputs={};routes=[route(p) for p,e in items];base=generate_many(a.model('general')[0],[(p,48) for p,e in items],16)
        for kind in ('general','composition'):
            ids=[i for i,k in enumerate(routes) if k==kind]
            if kind=='general':outputs.update((i,base[i]) for i in ids)
            elif ids:outputs.update(zip(ids,generate_many(a.model(kind)[0],[(items[i][0],48) for i in ids],16)))
        def first(s):return (s.strip().splitlines() or [''])[0]
        rows=[dict(prompt=p,expected=e,baseline=first(base[i]),adaptive=first(outputs[i]),route=routes[i],baseline_match=retrieval_benchmark.score(first(base[i]),e),adaptive_match=retrieval_benchmark.score(first(outputs[i]),e)) for i,(p,e) in enumerate(items)]
        out[group]=dict(total=len(rows),baseline=sum(x['baseline_match'] for x in rows),adaptive=sum(x['adaptive_match'] for x in rows),specialist_routes=routes.count('composition'),cases=rows)
    return out

def main():
    p=argparse.ArgumentParser();p.add_argument('--general',type=Path,default=settings.HOME/'development-v49'/'best.pt');p.add_argument('--specialist',type=Path,default=settings.HOME/'composition-v49'/'best.pt');s=p.add_subparsers(dest='command',required=True);c=s.add_parser('complete');c.add_argument('prompt');c.add_argument('--tokens',type=int,default=48);t=s.add_parser('topic');t.add_argument('name');t.add_argument('prompt');t.add_argument('--path');t.add_argument('--tokens',type=int,default=48);t.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite');b=s.add_parser('benchmark');b.add_argument('--output',type=Path);r=s.add_parser('resolve');r.add_argument('prompt');r.add_argument('--tokens',type=int,default=48);r=s.add_parser('resolve-topic');r.add_argument('name');r.add_argument('prompt');r.add_argument('--path');r.add_argument('--tokens',type=int,default=48);r.add_argument('--db',type=Path,default=settings.HOME/'source-waypoints.sqlite');args=p.parse_args()
    if args.command in ('resolve','resolve-topic'):
        from reference_transfer import resolve_pair,resolve_topic
        result=resolve_pair(args.prompt,args.tokens) if args.command=='resolve' else resolve_topic(args.db,args.name,args.prompt,args.path,args.tokens)
        print(json.dumps(result,indent=2,ensure_ascii=False));return
    if args.command in ('complete','topic'):
        import torch
        torch.set_num_threads(2);agent=Adaptive(args.general,args.specialist);r=agent.complete(args.prompt,args.tokens) if args.command=='complete' else complete_topic(agent,args.db,args.name,args.prompt,args.path,args.tokens);print(json.dumps(r,indent=2))
    else:
        r=evaluate(args.general,args.specialist)
        if args.output:args.output.write_text(json.dumps(r,indent=2))
        print(json.dumps({k:{key:value for key,value in v.items() if key!='cases'} for k,v in r.items()},indent=2))
if __name__=='__main__':main()
