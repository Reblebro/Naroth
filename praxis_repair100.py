"""Two actual scoped native repair attempts, independent Forge verifier.
Only generated predicates are admitted; no generated program is executed on host.
"""
import argparse,ast,time,tempfile
from pathlib import Path
import torch
import native,praxis100 as p,multiplicity99 as m
import self_develop96 as d,self_evolve97 as e,selfdev_policy97 as policy
import cognition_proposals97 as prior

COMPILER=policy.BY_ID["compiler-source-file"]
PROMPTS=(
    "Python condition: text s contains 'cannot open source file':",
    "Return membership test for 'cannot open source file' in variable s:",
    "# missing source file diagnostic, lowercase message s. Python predicate: ",
)
def compiler_patch(source,expr):
    tree=ast.parse(expr,mode="eval")
    p.require(len(expr)<=120 and sum(1 for _ in ast.walk(tree))<=24,"predicate size")
    allowed=(ast.Expression,ast.Compare,ast.In,ast.Name,ast.Load,ast.Constant,ast.BoolOp,ast.Or,ast.And)
    for node in ast.walk(tree):
        p.require(type(node) in allowed,"predicate AST")
        if type(node) is ast.Name:p.require(node.id=="s","predicate name")
        if type(node) is ast.Constant:p.require(type(node.value) is str and len(node.value)<=64,"predicate constant")
        if type(node) is ast.Compare:p.require(len(node.ops)==len(node.comparators)==1 and type(node.ops[0]) is ast.In and type(node.left) is ast.Constant and type(node.comparators[0]) is ast.Name,"membership form")
    p.require(type(tree.body) in (ast.Compare,ast.BoolOp),"predicate root")
    orig=ast.parse(source)
    nodes=[n for f in orig.body if isinstance(f,ast.FunctionDef) and f.name=="classify" for n in ast.walk(f) if type(n) is ast.Compare and ast.unparse(n)=="'cannot open include file' in s"]
    p.require(len(nodes)==1,"compiler baseline changed")
    return e.rewrite(source,nodes[0],"("+ast.unparse(nodes[0])+" or ("+expr+"))")
def assess(repo,target,source,before,image,kind,index,expr,extra):
    row=dict(target=target.id,backend=kind,index=index,expression=expr,**extra)
    try:
        if kind=="mutation":revised=expr
        elif target==COMPILER:revised=compiler_patch(source,expr);row["syntax_valid"]=True
        else:revised=prior.candidate_text(source,expr);row["syntax_valid"]=True
        patch=e.patch_for(repo,target,revised);row["patch_sha256"]=d.digest(patch);row["patch"]=patch.decode()
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)/"candidate";d.make_clone(repo,work);e.apply(work,target,patch)
            after=e.observe(work,image,time.monotonic()+180)
            row["status"]=e.compare(before,after,target.id);row["public"]=after["public"][target.id];row["heldout"]=after["heldout"][target.id];row["regression"]=after["regression"]
    except (ValueError,SyntaxError,KeyError,TypeError,OSError) as ex:row.update(status="invalid_candidate",reason=str(ex)[:300])
    return row
def main():
    a=argparse.ArgumentParser()
    for k in ("repo","parent","compose","selection","out"):a.add_argument("--"+k,type=Path,required=True)
    q=a.parse_args();torch.set_num_threads(2);repo=q.repo.resolve();head=d.oid(repo);image=d.image_id()
    decision=m.load(q.selection/"selection.json");cfg=p.plan()
    models=[("native-parent",q.parent,cfg["parent_sha256"]),("native-compose",q.compose,cfg["compose_sha256"]),("native-selected",q.selection/"winner.pt",decision["winner_sha256"])]
    before=e.observe(repo,image,time.monotonic()+180);p.require(before["regression"]["status"]=="passed","baseline regression")
    results=[]
    for target,prompts in ((prior.TARGET,prior.PROMPTS),(COMPILER,PROMPTS)):
        p.require(before["public"][target.id]["status"]=="failed","defect not reproduced")
        _,source=e.source_file(repo,target.path)
        for kind,path,sha in models:
            net,_=p.load_model(path,sha)
            for i,prompt in enumerate(prompts):
                start=time.monotonic();expr,calls=prior.generate(net,prompt,80)
                results.append(assess(repo,target,source,before,image,kind,i,expr,dict(checkpoint_sha256=sha,prompt_sha256=d.digest(prompt.encode()),calls=calls,seconds=time.monotonic()-start)))
        for i,(strategy,revised) in enumerate(e.mutations(source,target)):
            results.append(assess(repo,target,source,before,image,"mutation",i,revised,dict(strategy=strategy)))
    p.require(d.oid(repo)==head and d.clean(repo),"baseline mutated")
    counts={}
    for target in (prior.TARGET,COMPILER):
        counts[target.id]={kind:dict(attempted=sum(x["target"]==target.id and x["backend"]==kind for x in results),
              syntax_valid=sum(x["target"]==target.id and x["backend"]==kind and x.get("syntax_valid",False) for x in results),
              verified=sum(x["target"]==target.id and x["backend"]==kind and x["status"]=="verified_candidate" for x in results))
            for kind in ("native-parent","native-compose","native-selected","mutation")}
    d.atomic(q.out,dict(format="naroth-praxis-repair-v1",source=head,results=results,counts=counts,production_authorized=False))
    print("PRAXIS_REPAIR",m.canonical(dict(counts=counts,attempts=[dict(target=x["target"],backend=x["backend"],status=x["status"],reason=x.get("reason")) for x in results])),flush=True)
if __name__=="__main__":main()
