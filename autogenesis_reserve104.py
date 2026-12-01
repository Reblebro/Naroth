"""Independent frozen v6 reference validator. No training imports."""
import json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parent
RESERVE=ROOT/"autogenesis/reserve-v6.json"
def need(ok,msg):
    if not ok:raise ValueError(msg)
def answer(row):
    d,f,a=row["domain"],row["family"],row["args"]
    yes=lambda b:"yes" if b else "no"
    if d=="quantitative":
        x,y,z=a;v=[x+y-z,x*y-z,x//y,x%y,x*(y+z)][f]
    elif d=="logic":
        n,x,z,b,c=a;v=[yes(not b),yes(b),z,yes(b),yes(b)][f]
    elif d=="reading":
        n,x,t,u,col,co,*_=a;v=[co,u,x,u,co][f]
    elif d=="retrieval":
        n,x,z,i,j,k=a;v=[j,k,x,"paused","unknown"][f]
    elif d=="code":
        x,y,z,n,*extra=a
        v=(x+y)%z if f==0 else len(n+extra[0]) if f==1 else str(x%y==0) if f==2 else [x,y,z][extra[0]] if f==3 else x if y>z else z
    elif d=="planning":
        n,x,z,i,j,k,b=a;v=[yes(b),yes(not b),yes(b),z,i-j-k][f]
    else:raise ValueError("domain")
    return str(v)
def free_reference(r):
    f,a=r["family"],r["args"]
    if f=="arithmetic":x,y,z=a;return str(x*y-z)
    if f=="construction":
        x,y=a;need(r["digit"]==x and r["count"]==y and r["target"]==x*y,"construct contract");return "+".join([str(x)]*y)
    if f=="code":
        x,y=a;need(r["expected"]==[(i%x)*y for i in r["inputs"]],"code contract");return f"(x%{x})*{y}"
    if f=="retrieval":return str(a[3])
    if f=="planning":need(len(a)==len(set(a))==4,"plan order");return ",".join(a)
    if f=="dialogue":return str(a[3])
    raise ValueError("family")
def validate(path=RESERVE):
    data=json.loads(Path(path).read_text());rows=data["rows"];free=data["free"]
    need(data["id"]=="naroth-autogenesis-reserve-v6" and len(rows)==240 and len(free)==48,"reserve size")
    allrows=rows+free;norm=lambda x:re.sub(r"\s+","",x).casefold()
    need(len({r["id"] for r in allrows})==len({norm(r["prompt"]) for r in allrows})==288,"prompt uniqueness")
    need(len({json.dumps([r.get("domain",r["family"]),r["family"],r["args"]],sort_keys=True) for r in allrows})==288,"typed instance uniqueness")
    need(len(data["domains"])==6 and len(set(data["domains"]))==6,"domains")
    for d in data["domains"]:
        sub=[r for r in rows if r["domain"]==d]
        need(len(sub)==40 and all(sum(r["answer"]==i for r in sub)==10 for i in range(4)) and all(sum(r["family"]==i for r in sub)==8 for i in range(5)),"family and label balance")
    for r in rows:
        need(type(r["answer"]) is int and 0<=r["answer"]<4 and len(set(r["options"]))==4 and r["options"][r["answer"]]==answer(r),"reference answer "+r["id"])
        need(len(r["prompt"].encode())+1<=192,"context")
        need(r["prompt"].endswith("\n"+" ".join("ABCD"[i]+")"+o for i,o in enumerate(r["options"]))+"\nAnswer:"),"choice binding")
    for r in free:
        need(r["answer"]==free_reference(r) and len(r["prompt"].encode())+41<=192,"constructive reference "+r["id"])
    need(all(sum(r["family"]==f for r in free)==8 for f in ("arithmetic","construction","code","retrieval","planning","dialogue")),"constructive balance")
    return data
if __name__=="__main__":
    d=validate();print("AUTOGENESIS_RESERVE",len(d["rows"]),len(d["free"]),"288 normalized/typed identities; independently checked reference answers")
