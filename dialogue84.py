"""v84: train a word-aware dialogue specialist alongside the character CNN.
Research only: authored answers, no live checkpoint changes. Select using dev only.
"""
import argparse, collections, hashlib, itertools, json, math, random, re
from pathlib import Path
import torch
from torch import nn
from torch.nn import functional as F
from dialogue82 import Dialogue, UNKNOWN, normalized, tensors, predict
from dialogue83 import augmented, Evidence, decorate, summarize

# One new development and one blind final utterance per supported family.
DEV_WORDING = (
 "Greetings to you my digital companion", "How have things been for you lately",
 "What title should I use for you", "Would you join me for a conversation",
 "I am thankful for your assistance", "I need to leave until we meet again",
 "Which jobs are within your abilities", "Are you a living organism",
 "Is your software hosted on this device", "Describe how your training changes you",
 "What kind of programming is Python used for", "Explain a reusable block of instructions",
 "Explain a name that stores a value", "How can instructions repeat in code",
 "Explain the temporary storage used by running programs", "Why does daylight make the atmosphere appear blue",
 "What fuels the glow of distant stars", "What force attracts two masses",
 "Describe a machine that processes data", "Today has been a wonderful day for me",
 "I am having an upsetting time", "You mean a lot to me Seth",
 "Can you retain what we discussed previously", "Are you able to alter your own source code",
 "Could you put that in easier terms", "Is your response guaranteed to be accurate",
 "What do I get by adding two to two", "Give me a humorous line",
 "Describe a machine that performs physical actions", "What does the term AI stand for",
)
FINAL_WORDING = (
 "Hey there my digital buddy", "Have you been doing okay lately",
 "What is the proper way to address you", "Would you keep me company by talking",
 "Your assistance is much appreciated", "I'll be off now until another time",
 "Which kinds of tasks are you equipped to handle", "Are you an organic creature",
 "Is your model operating on this laptop", "What happens to your knowledge when you are trained",
 "Describe the programming language called Python", "What is a reusable callable in a program",
 "What is an identifier referring to a value", "How do programmers repeat a set of commands",
 "What holds information while a computer program is active", "What causes the blue appearance of the daytime atmosphere",
 "How does nuclear fusion make a star luminous", "What attracts bodies with mass toward each other",
 "What sort of device follows instructions to process information", "Everything is going wonderfully for me today",
 "I've been feeling miserable lately", "I cherish your company Seth",
 "Can you recall the things we talked about before", "Could you rewrite your own software",
 "I am lost could you clarify what you meant", "Is there any guarantee that your answers are correct",
 "How many is two added to another two", "Share something that would make me chuckle",
 "What is an automated physical machine", "What is meant by artificial intelligence in computing",
)
DEV_NEG = (
 "Say hello to my neighbor for me", "What are the symptoms of a cold",
 "What name did I give my dog", "Can we converse in Spanish",
 "Please thank the delivery driver", "When does the next train leave",
 "Can you start my game", "Is my houseplant alive", "Where is my laptop charger",
 "How do I train a horse", "Install Python on my desktop", "Write a function to steal a password",
 "Calculate the value of this variable", "Run this loop in my terminal",
 "How much RAM should I buy", "What is the weather under the blue sky",
 "Which star is nearest to Earth", "What is the gravity on Jupiter",
 "Which computer should I purchase", "Play a happy song", "Is my friend sad",
 "Send this message to my friend", "What was my childhood address", "Update the printer firmware",
 "Explain quantum mechanics", "Correct the spelling in this document", "What is twenty plus two",
 "Find a comedy film", "Where can I purchase a robot", "What AI model should I download",
)
FINAL_NEG = (
 "Greet my boss on my behalf", "How is my sister doing", "What is the name of my cat",
 "Please translate this phrase into English", "Send an appreciation letter to my teacher",
 "Tell me when my flight departs", "Can you open my banking application",
 "Are the bacteria in this yogurt living organisms", "Where did I leave my phone",
 "How do I train a neural network on my photos", "Which Python package should I install",
 "Generate a function to sort my files", "Print the value of the variable named total",
 "Execute a repetitive task on my computer", "What amount of memory does my laptop have",
 "Will the sky be clear tomorrow", "How many stars are visible from my house",
 "How strong is gravity on Mars", "Find a computer for under five hundred dollars",
 "Make a playlist of cheerful music", "Why is my friend feeling miserable",
 "Can you call my friend", "Can you retrieve my deleted chats", "Install the latest software update",
 "Explain why my car will not start", "Check the accuracy of this bank statement",
 "What is two plus three", "Recommend a funny movie", "Build me a robotic arm",
 "What is the latest AI company valuation",
)

def groups():
    train, dev, old, history, fresh = augmented()
    if len(DEV_WORDING)!=UNKNOWN or len(FINAL_WORDING)!=UNKNOWN:
        raise ValueError("family count changed")
    dev=dev+[(p,i) for i,p in enumerate(DEV_WORDING)]+[(p,UNKNOWN) for p in DEV_NEG]
    blind=[(p,i) for i,p in enumerate(FINAL_WORDING)]+[(p,UNKNOWN) for p in FINAL_NEG]
    all_groups=(train,dev,old,history,fresh,blind)
    seen=set()
    for group in all_groups:
        keys=[normalized(p) for p,_ in group]
        if len(set(keys))!=len(keys) or seen.intersection(keys):
            raise ValueError("overlapping evaluation wording")
        seen.update(keys)
    return all_groups

def words(p):
    tokens=re.findall(r"[a-z0-9]+",normalized(p))
    return set(["w:"+w for w in tokens]+["b:"+a+" "+b for a,b in zip(tokens,tokens[1:])])

class WordView:
    def __init__(self,train):
        self.vocab=sorted(set().union(*(words(p) for p,_ in train)))
        self.index={w:i for i,w in enumerate(self.vocab)}
    def encode(self,rows):
        x=torch.zeros(len(rows),len(self.vocab))
        for i,(p,_) in enumerate(rows):
            ids=[self.index[w] for w in words(p) if w in self.index]
            if ids:x[i,ids]=1/math.sqrt(len(ids))
        return x

def word_model(n):
    return nn.Sequential(nn.Linear(n,96),nn.GELU(),nn.Dropout(.12),nn.Linear(96,UNKNOWN+1))

@torch.inference_mode()
def rows_for(char,word,view,rows):
    char.eval();word.eval()
    raw=predict(char,rows)
    scores=word(view.encode(rows)).softmax(-1)
    q,ix=scores.topk(2,dim=-1)
    return [dict(r,word=int(i[0]),word_conf=float(v[0]),word_margin=float(v[0]-v[1])) for r,i,v in zip(raw,ix,q)]

def accept(r,c):
    return (r["predicted"]!=UNKNOWN and r["word"]==r["predicted"]
            and r["confidence"]>=c[0] and r["margin"]>=c[1]
            and r["word_conf"]>=c[2] and r["word_margin"]>=c[3])

def score(rows,c):
    selected=[r for r in rows if accept(r,c)]
    supported=sum(r["expected"]!=UNKNOWN for r in rows)
    correct=sum(r["expected"]==r["predicted"] for r in selected)
    return dict(total=len(rows),supported=supported,unknown=len(rows)-supported,
                raw_correct=sum(r["expected"]==r["predicted"] for r in rows),
                correct_answers=correct,wrong_answers=len(selected)-correct,
                unknown_rejected=sum(r["expected"]==UNKNOWN and not accept(r,c) for r in rows),
                abstained=len(rows)-len(selected))

def choose(rows):
    candidates=[]
    for c in itertools.product((.35,.55,.75,.9,1.01),(.05,.2,.4),(.25,.45,.65,.85),(.05,.2,.4)):
        s=score(rows,c)
        if not s["wrong_answers"]:
            # Prefer the least restrictive threshold on equal dev coverage.
            candidates.append((s["correct_answers"],-sum(c),c))
    return max(candidates)[2]

def passes(results):
    minimum={"old":8,"history":8,"fresh":8,"blind":20}
    return all(results[k]["correct_answers"]>=n and results[k]["wrong_answers"]==0
               and results[k]["unknown_rejected"]==results[k]["unknown"] for k,n in minimum.items())

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--warm",type=Path,required=True)
    p.add_argument("--steps",type=int,default=1200)
    p.add_argument("--seed",type=int,default=84)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    if not 100<=a.steps<=3000 or a.out.exists():p.error("invalid training budget")
    torch.set_num_threads(2);torch.manual_seed(a.seed);rng=random.Random(a.seed)
    train,dev,old,history,fresh,blind=groups()
    view=WordView(train);char=Dialogue();word=word_model(len(view.vocab))
    char.load_state_dict(torch.load(a.warm,map_location="cpu",weights_only=True),strict=True)
    previous=json.loads(a.warm.with_name("report.json").read_text())
    evaluation=dict(old=old,history=history,fresh=fresh,blind=blind)
    evidence=Evidence(train)
    before={k:summarize(decorate(predict(char,v),evidence),previous["thresholds"]) for k,v in evaluation.items()}
    x,y=tensors(train);wx=view.encode(train)
    bylabel=collections.defaultdict(list)
    for i,(_,label) in enumerate(train):bylabel[label].append(i)
    opt=torch.optim.AdamW([{"params":char.parameters(),"lr":.00035},{"params":word.parameters(),"lr":.002}])
    best=None;bestkey=(-1,-1);selected=0
    for step in range(1,a.steps+1):
        char.train();word.train()
        ids=[rng.choice(bylabel[UNKNOWN]) for _ in range(16)]
        ids += [rng.choice(bylabel[rng.randrange(UNKNOWN)]) for _ in range(48)]
        opt.zero_grad(set_to_none=True)
        loss=F.cross_entropy(char(x[ids]),y[ids],label_smoothing=.02)+F.cross_entropy(word(wx[ids]),y[ids],label_smoothing=.02)
        if not torch.isfinite(loss):raise ValueError("nonfinite loss")
        loss.backward();torch.nn.utils.clip_grad_norm_(list(char.parameters())+list(word.parameters()),1.);opt.step()
        if step%100==0 or step==a.steps:
            rows=rows_for(char,word,view,dev);c=choose(rows);s=score(rows,c)
            key=(s["correct_answers"],s["raw_correct"])
            if key>bestkey:
                bestkey=key;selected=step;best=({k:v.detach().clone() for k,v in char.state_dict().items()},{k:v.detach().clone() for k,v in word.state_dict().items()},c)
            print("STEP",step,json.dumps(s),flush=True)
    char.load_state_dict(best[0]);word.load_state_dict(best[1]);c=best[2]
    details={k:rows_for(char,word,view,v) for k,v in dict(dev=dev,**evaluation).items()}
    results={k:score(v,c) for k,v in details.items()}
    gate=passes(results)
    report=dict(seed=a.seed,steps=a.steps,selected_step=selected,train_count=len(train),thresholds=c,
                before=before,results=results,details=details,research_gate=gate,
                warm_sha256=hashlib.sha256(a.warm.read_bytes()).hexdigest(),
                scope="Detached neural intent research; no free-form answer generation or deployment.")
    a.out.mkdir(parents=True);torch.save(dict(char=best[0],word=best[1],vocab=view.vocab,thresholds=c),a.out/"candidate.pt")
    (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("RESULT",json.dumps({k:v for k,v in report.items() if k!="details"}),flush=True)

if __name__=="__main__":main()
