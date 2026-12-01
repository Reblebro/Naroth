"""Frozen native-only broad capability battery v1. No training imports.
Four-choice forced selection from raw native logits, equal domain weights.
No external models, retrieval tools, or candidate code execution.
"""
import argparse,hashlib,json,random,time,sys,ast,operator
from pathlib import Path
import torch
import native
ROOT=Path(__file__).resolve().parent
DATA=ROOT/"cognition-broad-v1.json"
LABELS="ABCD"
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def check_expr(expr,x):
    def run(n):
        if type(n) is ast.Name and n.id=="x":return x
        if type(n) is ast.Constant and type(n.value) is int:return n.value
        if type(n) is ast.BinOp and type(n.op) in (ast.Add,ast.Sub,ast.Mult,ast.FloorDiv):
            return {ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.FloorDiv:operator.floordiv}[type(n.op)](run(n.left),run(n.right))
        raise ValueError("invalid expression")
    return run(ast.parse(expr,mode="eval").body)
def validate(data):
    rows=data["rows"];assert len(rows)==240 and len({r["id"] for r in rows})==240
    assert len({r["prompt"] for r in rows})==240
    for d in data["domains"]:
        sub=[r for r in rows if r["domain"]==d];assert len(sub)==40
        assert all(sum(r["answer"]==i for r in sub)==10 for i in range(4))
    for r in rows:
        assert len(set(r["options"]))==4 and 0<=r["answer"]<4
        if "repair" in r:
            k=r["constant"];expected=lambda x:x+k if r["repair"]=="add" else x*x+k
            good=[i for i,expr in enumerate(r["options"]) if all(check_expr(expr,x)==expected(x) for x in r["inputs"])]
            assert good==[r["answer"]]
    return rows
@torch.inference_mode()
def evaluate(path):
    data=json.loads(DATA.read_text());rows=validate(data)
    start=time.monotonic();m,c=native.load(path);m.eval()
    results=[]
    for r in rows:
        ids=[native.BOS]+native.encode(r["prompt"])
        # Same documented context-window rule as native.generate.
        ids=ids[-m.config["context"]:]
        z=m(torch.tensor([ids]))[0,-1,[ord(x) for x in LABELS]]
        if not torch.isfinite(z).all():raise ValueError("nonfinite inference")
        guess=int(z.argmax());results.append(dict(id=r["id"],domain=r["domain"],guess=guess,correct=guess==r["answer"],truncated=len(ids)<1+len(native.encode(r["prompt"]))))
    groups={d:dict(correct=sum(x["correct"] for x in results if x["domain"]==d),total=40) for d in data["domains"]}
    return dict(benchmark=data["id"],dataset_sha256=sha(DATA),evaluator_sha256=sha(Path(__file__)),native_source_sha256=sha(Path(native.__file__)),checkpoint_sha256=sha(path),config=m.config,step=c.get("step"),parameters=sum(x.numel() for x in m.parameters()),torch=torch.__version__,scope=data["scope"],seed=data["seed"],choice_order="frozen",threads=2,temperature=0,answer_tokens=1,groups=groups,correct=sum(x["correct"] for x in results),total=len(results),truncated=sum(x["truncated"] for x in results),seconds=time.monotonic()-start,rows=results)
def compare(a,b):
    for key in ("benchmark","dataset_sha256","evaluator_sha256","native_source_sha256","config","torch","scope","seed","choice_order","threads","temperature","answer_tokens","total"):
        if a[key]!=b[key]:raise ValueError("unmatched "+key)
    if [r["id"] for r in a["rows"]]!=[r["id"] for r in b["rows"]]:raise ValueError("unmatched tasks")
    rng=random.Random(97051);deltas=[[int(y["correct"])-int(x["correct"]) for x,y in zip(a["rows"],b["rows"]) if x["domain"]==d] for d in a["groups"]]
    boots=sorted(sum(sum(rng.choice(v) for _ in v) for v in deltas)/240*100 for _ in range(2000))
    return dict(before=a["correct"],after=b["correct"],total=240,delta_pp=(b["correct"]-a["correct"])/2.4,relative=(b["correct"]-a["correct"])/a["correct"]*100 if a["correct"] else None,paired_stratified_bootstrap_95_pp=[boots[50],boots[1949]],wins=sum(v==1 for g in deltas for v in g),losses=sum(v==-1 for g in deltas for v in g))
def main():
    p=argparse.ArgumentParser();p.add_argument("--model",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--baseline",type=Path);a=p.parse_args()
    torch.set_num_threads(2);r=evaluate(a.model)
    if a.baseline:r["comparison"]=compare(json.loads(a.baseline.read_text()),r)
    a.out.write_text(json.dumps(r,indent=2)+"\n")
    print("COGNITION",json.dumps({k:v for k,v in r.items() if k!="rows"}),flush=True)
if __name__=="__main__":main()
