"""Improve dialogue generalization using neural predictions and independent lexical agreement.
Calibration uses development examples only; no claim of unrestricted dialogue.
"""
import argparse, collections, hashlib, json, math, random, re, time
from pathlib import Path
import torch
from torch.nn import functional as F
from dialogue82 import Dialogue, UNKNOWN, normalized, splits, tensors, predict, metrics

# Separate new wording sets. Old test failures are measured again but never
# inserted verbatim into training, calibration, or model selection.
HARD_TRAIN=(
 "could you execute an application", "please start a program", "can you control my machine",
 "could you manage my files", "can you help me purchase something", "what is the price of fuel",
 "could you reserve a room", "please schedule an event", "can you send an email",
 "can you speak French", "what is the name of my neighbor", "what is my current location",
 "how does a television work", "how do I repair my car", "what did I eat yesterday",
 "why is my internet slow", "can you train my dog", "explain how a refrigerator works",
 "tell me about today's financial market", "could you move this document",
 "can you identify that person", "what happened in the news", "do you know my address",
 "what can you tell me about cooking", "how much money is in my account",
 "can you create an account", "please check the computer temperature", "read my messages",
 "what is a tree", "tell me about the ocean", "how are my batteries doing",
 "do you have access to my photos", "what is the meaning of this song", "can you modify the game",
)
HARD_DEV=(
 "will you start an application for me", "how do I book an appointment",
 "can you check my bank balance", "what is the price of a car", "tell me the news from today",
 "what does a washing machine do", "please arrange a visit", "are you able to access my camera",
 "could you read my email", "do you know what my friend said",
)
HARD_TEST=(
 "would you execute a program for me", "are you able to purchase concert tickets",
 "can you open a spreadsheet", "do you know how much my house costs",
 "what are the current stock prices", "tell me how to fix a bicycle",
 "what makes a toaster work", "can you access my contacts",
 "please look at my saved messages", "could you switch my lights off",
 "what is my friend's name", "can you teach my cat a trick",
 "what does my calendar say", "will you update my account",
 "why is my phone overheating", "would you speak German with me",
)
FRESH_SUPPORTED=(
 ("Hello, Seth, nice to meet you",0),("How are you feeling right now",1),
 ("Please introduce yourself by name",2),("Could we talk together in English",3),
 ("I wanted to thank you for the help",4),("I'm going now, see you next time",5),
 ("Are you a human being or artificial intelligence",7),("What role does training play in your learning",9),
 ("What is a function in a computer program",11),("Why do stars produce light",16),
 ("I am feeling really low today",20),("Is there a chance your answer is wrong",25),
)
STOP={"a","an","the","to","of","for","is","are","do","does","you","your","me","my","i","it","this","that","please","could","can","would","will","what","how","tell","about","with","in","and","be","have"}
def features(text):
    words=re.findall(r"[a-z0-9]+",normalized(text))
    content=[w for w in words if w not in STOP]
    feats={"w:"+w for w in content}
    for w in content:
        padded="^"+w+"$"
        feats.update("c:"+padded[i:i+3] for i in range(len(padded)-2))
    feats.update("b:"+a+" "+b for a,b in zip(content,content[1:]))
    return feats
class Evidence:
    def __init__(self,train):
        docs=[(features(p),i) for p,i in train]
        df=collections.Counter(f for fs,_ in docs for f in fs)
        self.idf={f:1+math.log((1+len(docs))/(1+n)) for f,n in df.items()}
        self.docs=[(fs,i,math.sqrt(sum(self.idf[f]**2 for f in fs))) for fs,i in docs]
    def compare(self,p):
        f=features(p)
        length=math.sqrt(sum(self.idf.get(k,1)**2 for k in f))
        scores={}
        if not length:return UNKNOWN,0.,0.
        for fs,i,n in self.docs:
            if n:
                s=sum(self.idf[k]**2 for k in f&fs)/(length*n)
                scores[i]=max(scores.get(i,0),s)
        order=sorted(scores,key=lambda i:(-scores[i],i))
        if not order:return UNKNOWN,0.,0.
        return order[0],scores[order[0]],scores[order[0]]-(scores[order[1]] if len(order)>1 else 0)
def augmented():
    tr,d,t,h=splits()
    extra=[(p,UNKNOWN) for p in HARD_TRAIN]
    dev=d+[(p,UNKNOWN) for p in HARD_DEV]
    fresh=list(FRESH_SUPPORTED)+[(p,UNKNOWN) for p in HARD_TEST]
    groups=[tr+extra,dev,t,h,fresh]
    for i,a in enumerate(groups):
        for b in groups[:i]:
            overlap={normalized(p) for p,_ in a}&{normalized(p) for p,_ in b}
            if overlap:raise ValueError("split overlap: "+str(overlap))
    return groups
def decorate(rows,evidence):
    out=[]
    for r in rows:
        i,s,m=evidence.compare(r["prompt"])
        out.append(dict(r,lexical=i,similarity=s,lexical_margin=m))
    return out
def decision(r,cfg):
    return (r["predicted"]!=UNKNOWN and r["confidence"]>=cfg[0] and r["margin"]>=cfg[1]
            and r["predicted"]==r["lexical"] and r["similarity"]>=cfg[2] and r["lexical_margin"]>=cfg[3])
def summarize(rows,cfg):
    selected=[r for r in rows if decision(r,cfg)]
    unknown=[r for r in rows if r["expected"]==UNKNOWN]
    correct=sum(r["expected"]==r["predicted"] for r in selected)
    return {"raw_correct":sum(r["expected"]==r["predicted"] for r in rows),"total":len(rows),
            "correct_answers":correct,"wrong_answers":len(selected)-correct,
            "supported":len(rows)-len(unknown),"unknown":len(unknown),
            "unknown_rejected":sum(not decision(r,cfg) for r in unknown),
            "abstained":len(rows)-len(selected)}
def calibrate(rows):
    candidates=[]
    for t in (.4,.55,.7,.85,.95,1.01):
        for m in (.1,.25,.4):
            for s in (.12,.22,.32,.42):
                for gap in (0.,.03,.07):
                    cfg=(t,m,s,gap);r=summarize(rows,cfg)
                    if r["wrong_answers"]==0:candidates.append((r["correct_answers"],t,m,s,gap))
    return max(candidates)[1:]
def main():
    p=argparse.ArgumentParser();p.add_argument("--warm",type=Path,required=True);p.add_argument("--steps",type=int,default=800);p.add_argument("--out",type=Path,default=Path("runs83"));a=p.parse_args()
    if not 100<=a.steps<=3000 or a.out.exists():p.error("invalid training budget")
    torch.set_num_threads(2);torch.manual_seed(83);rng=random.Random(8301)
    train,dev,old,historical,fresh=augmented();evidence=Evidence(train)
    m=Dialogue();m.load_state_dict(torch.load(a.warm,map_location="cpu",weights_only=True),strict=True)
    old_report=json.loads(a.warm.with_name("report.json").read_text())
    before={k:metrics(predict(m,v),old_report["threshold"],old_report["margin"]) for k,v in (("old",old),("fresh",fresh))}
    x,y=tensors(train);bylabel=collections.defaultdict(list)
    for i,(_,label) in enumerate(train):bylabel[label].append(i)
    opt=torch.optim.AdamW(m.parameters(),lr=.0005)
    best=None;bestkey=(-1,-1);selected=0;started=time.monotonic()
    def consider(step):
        nonlocal best,bestkey,selected
        rows=decorate(predict(m,dev),evidence);cfg=calibrate(rows);r=summarize(rows,cfg)
        key=(r["correct_answers"],r["raw_correct"])
        if key>bestkey:bestkey=key;selected=step;best={k:v.detach().clone() for k,v in m.state_dict().items()}
        print("STEP",step,json.dumps(r),flush=True)
    consider(0)
    for step in range(1,a.steps+1):
        m.train()
        ids=[rng.choice(bylabel[UNKNOWN]) for _ in range(16)]
        ids.extend(rng.choice(bylabel[rng.randrange(UNKNOWN)]) for _ in range(32))
        opt.zero_grad(set_to_none=True)
        loss=F.cross_entropy(m(x[ids]),y[ids],label_smoothing=.04)
        if not torch.isfinite(loss):raise ValueError("nonfinite loss")
        loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.);opt.step()
        if step%100==0 or step==a.steps:consider(step)
    m.load_state_dict(best);cfg=calibrate(decorate(predict(m,dev),evidence))
    results={}
    for name,rows in (("dev",dev),("old",old),("historical",historical),("fresh",fresh)):
        raw=decorate(predict(m,rows),evidence)
        results[name]={"metrics":summarize(raw,cfg),"details":raw}
    f=results["fresh"]["metrics"];o=results["old"]["metrics"]
    gate=(f["correct_answers"]>=8 and f["wrong_answers"]==0 and o["wrong_answers"]==0 and o["correct_answers"]>=8)
    report={"steps":a.steps,"selected_step":selected,"training_prompts":len(train),"before":before,"thresholds":cfg,
            "results":results,"research_gate":gate,"warm_sha256":hashlib.sha256(a.warm.read_bytes()).hexdigest(),
            "seconds":time.monotonic()-started,"scope":"Neural intent classifier plus independent lexical agreement and authored-answer selection; not general conversation."}
    a.out.mkdir();torch.save(m.state_dict(),a.out/"dialogue.pt")
    (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("RESULT",json.dumps({"before":before,"after":{k:v["metrics"] for k,v in results.items()},"selected":selected,"gate":gate,"thresholds":cfg}),flush=True)
if __name__=="__main__":main()
