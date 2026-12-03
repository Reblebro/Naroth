"""Actual native source-repair proposal experiment on an existing defect.
Compare free-form generated guard expressions to deterministic mutations.
The model sees only public contract evidence, never held-out expected results.
No candidate execution outside the existing networkless sandbox.
"""
import argparse,ast,json,re,tempfile,time
from pathlib import Path
import torch,native
import self_develop96 as d
import self_evolve97 as e
import selfdev_policy97 as p

TARGET=p.BY_ID["meminfo-unit-integrity"]
PROMPTS=(
    "# Linux memory parser: only accept known kB units; reject missing, wrong or extra fields.\ndef valid(fields):\n    return ",
    "# fields is a split meminfo line. Valid: name number kB. Invalid: missing unit, other unit, extra token.\ndef valid(fields):\n    return ",
    "# validate meminfo tokens and require correct units\ndef good(fields):\n    return ",
)
def validate(expr):
    if not expr or len(expr)>160:raise ValueError("expression bound")
    root=ast.parse(expr,mode="eval")
    allowed=(ast.Expression,ast.BoolOp,ast.And,ast.Or,ast.UnaryOp,ast.Not,ast.Compare,ast.Eq,ast.NotEq,ast.Lt,ast.LtE,ast.Gt,ast.GtE,ast.Call,ast.Name,ast.Load,ast.Constant,ast.Subscript)
    if sum(1 for _ in ast.walk(root))>48:raise ValueError("AST bound")
    for node in ast.walk(root):
        if type(node) not in allowed:raise ValueError("unapproved syntax")
        if isinstance(node,ast.Name) and node.id not in ("fields","len"):raise ValueError("unapproved name")
        if isinstance(node,ast.Call) and (not isinstance(node.func,ast.Name) or node.func.id!="len" or len(node.args)!=1 or node.keywords or not isinstance(node.args[0],ast.Name) or node.args[0].id!="fields"):raise ValueError("unapproved call")
        if isinstance(node,ast.Constant) and (type(node.value) not in (int,str,bool) or len(str(node.value))>32):raise ValueError("constant bound")
    return root

@torch.inference_mode()
def generate(m,prompt,budget=80):
    m.eval();ids=[native.BOS]+native.encode(prompt);out=[];calls=0
    for _ in range(budget):
        z=m(torch.tensor([ids[-m.config["context"]:]]))[0,-1].clone();calls+=1
        z[native.PAD]=z[native.BOS]=-float("inf")
        if not torch.isfinite(z[:256]).all():raise ValueError("nonfinite model output")
        token=int(z.argmax())
        if token==native.EOS or token==10:break
        ids.append(token);out.append(token)
    return native.decode(out).strip(),calls

def candidate_text(source,expr):
    validate(expr)
    tree=ast.parse(source)
    matches=[n for fn in tree.body if isinstance(fn,ast.FunctionDef) and fn.name==TARGET.symbol for n in ast.walk(fn) if isinstance(n,ast.Compare) and ast.unparse(n)=="len(fields) >= 2"]
    if len(matches)!=1:raise ValueError("source guard changed")
    return e.rewrite(source,matches[0],"("+expr+")")
def assess(repo,source,before,image,kind,expr,index,extra):
    row=dict(backend=kind,index=index,expression=expr,**extra)
    try:
        revised=candidate_text(source,expr) if kind.startswith("native") else expr
        patch=e.patch_for(repo,TARGET,revised)
        row["patch_sha256"]=d.digest(patch);row["patch"]=patch.decode()
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)/"candidate";d.make_clone(repo,work);e.apply(work,TARGET,patch)
            after=e.observe(work,image,time.monotonic()+180)
            row["status"]=e.compare(before,after,TARGET.id)
            row["public"]=after["public"][TARGET.id];row["heldout"]=after["heldout"][TARGET.id];row["regression"]=after["regression"]
    except (ValueError,SyntaxError,KeyError,TypeError,OSError) as ex:row.update(status="invalid_candidate",reason=str(ex)[:300])
    return row
def main():
    a=argparse.ArgumentParser();a.add_argument("--repo",type=Path,required=True);a.add_argument("--parent",type=Path,required=True);a.add_argument("--candidate",type=Path,required=True);a.add_argument("--out",type=Path,required=True);q=a.parse_args()
    repo=q.repo.resolve();head=d.oid(repo);image=d.image_id();torch.set_num_threads(2)
    _,source=e.source_file(repo,TARGET.path);before=e.observe(repo,image,time.monotonic()+180)
    if before["public"][TARGET.id]["status"]!="failed" or before["regression"]["status"]!="passed":raise ValueError("defect not reproduced")
    results=[]
    for kind,path in (("native-parent",q.parent),("native-refined",q.candidate)):
        model,_=native.load(path);digest=d.digest(path.read_bytes())
        for index,prompt in enumerate(PROMPTS):
            start=time.monotonic();expr,calls=generate(model,prompt)
            results.append(assess(repo,source,before,image,kind,expr,index,dict(checkpoint_sha256=digest,prompt_sha256=d.digest(prompt.encode()),model_forward_calls=calls,elapsed_inference_seconds=time.monotonic()-start,max_answer_tokens=80)))
    for index,(strategy,revised) in enumerate(e.mutations(source,TARGET)):
        results.append(assess(repo,source,before,image,"mutation",revised,index,dict(strategy=strategy)))
    if d.oid(repo)!=head or not d.clean(repo):raise ValueError("original changed")
    counts={kind:dict(attempted=sum(r["backend"]==kind for r in results),verified=sum(r["backend"]==kind and r["status"]=="verified_candidate" for r in results)) for kind in ("native-parent","native-refined","mutation")}
    out=dict(source=head,target=TARGET.id,sandbox_image=image,baseline=before,results=results,counts=counts,production_activated=False,scope="actual greedy native generation; fixed AST edit scope; no auto-promotion")
    d.atomic(q.out,out);print("NATIVE_PROPOSALS",d.canonical(dict(counts=counts,attempts=[dict(backend=x["backend"],status=x["status"],reason=x.get("reason"),model_forward_calls=x.get("model_forward_calls")) for x in results])),flush=True)
if __name__=="__main__":main()
