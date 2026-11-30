"""Continue the best v75 research checkpoint, emphasizing transfer and language."""
import argparse,hashlib,json,random,time
from pathlib import Path
import torch,native
from native_growth73 import row,pack,count
from native_conversation68 import FAMILIES,chat_rows,code_rows,score,HELD_OUT,SMOKE
from parallel_train75 import split,evaluate,compact,batch_reasoning

# New development and test wording is separate from the added training examples.
MORE={
 0:["Welcome Seth","Salutations","It's nice to meet you","Hello to you","Hey my AI"],
 1:["How are things with you","How is life treating you","Are things going well","How is your morning going","How are you holding up"],
 2:["Which name belongs to you","Give me your name","Tell me who you are","Identify yourself","What should I address you as"],
 3:["Will you talk with me","Can I chat with you in English","Could we have a conversation","Can you converse","Will you speak to me"],
 4:["I'm grateful for your help","Thanks for assisting","That was helpful thank you","Thank you for your support","I am grateful"],
 5:["I'll see you again","We will speak again later","Have a good night","I'm leaving now","I'll be back another day"],
 7:["Are you a living person","Are you a human or a program","Are you made of software","Are you a human like me","Are you biologically alive"],
 9:["What changes your neural weights","Does training improve you","Do you learn from examples","How does training help you","What makes you learn"],
 11:["What are named functions in programming","Explain a code routine","How does a function work in code","What is a callable piece of code","Describe functions"],
 16:["Where does starlight come from","How is light created inside stars","Why does a star emit light","What powers a glowing star","Explain stellar energy"],
 20:["I'm having a difficult day","I'm feeling quite down","Things are going badly today","I feel miserable","Today has been difficult"],
 25:["Could your response be mistaken","Can you make an error","Should I check your answers","Do you sometimes give incorrect answers","Is your information infallible"],
}
DEV=[("Hi to you Seth",["hello","seth"]),("How are things on your end",["ready","talk"]),("What do people call you",["seth"]),("Could you converse with me in English",["talk","english"]),("Many thanks for assisting",["welcome"]),("I must go now goodbye",["later","care"]),("Are you a biological human",["ai","person"]),("What helps you acquire knowledge",["learn","training"]),("Explain a named code routine",["function","code"]),("What gives stars their light",["star","gas"]),("Today has been upsetting",["sorry","talk"]),("Might your answer be incorrect",["wrong","checked"])]
FRESH=[("Hello and welcome Seth",["hello","seth"]),("How has your morning been going",["ready","talk"]),("Please tell me your identity",["seth"]),("Would you be able to hold a conversation in English",["talk","english"]),("You have my gratitude for the assistance",["welcome"]),("I will speak with you on another occasion",["later","care"]),("Are you a person made of flesh",["ai","person"]),("By what process do you improve your knowledge",["learn","training"]),("Describe a function used in computer programs",["function","code"]),("What produces the light from a star",["star","gas"]),("I am not having a very good day",["sorry","talk"]),("Could the information you give be wrong",["wrong","checked"])]
def key(s):return s.lower().strip().rstrip("?! .")
def language_rows(ctx):
 blocked={key(p) for p,_ in HELD_OUT+DEV+FRESH}
 rows=[(r,s) for r,s in chat_rows(ctx) if key(native.decode(r[1:s+1])) not in blocked]
 for i,prompts in MORE.items():
  answer=FAMILIES[i][1]
  for prompt in prompts:
   for p in (prompt,prompt.lower(),prompt+"?",prompt+"."):
    if key(p) not in blocked:rows.append(row(p," "+answer,ctx))
 return rows
def accuracy(m,cases):return sum(x["pass"] for x in score(m,cases))
def full(m,cases,extra):
 a=evaluate(m,cases);a["new_chat"]=accuracy(m,extra);return a
def rank(m,base,mode):
 retained=m["code"]>=base["code"] and m["syntax"]>=base["syntax"] and m["smoke"]>=base["smoke"]
 if mode=="language":return (retained,m["trace"]>=max(0,base["trace"]-5),m["new_chat"],m["trace"],m["chat"])
 return (retained,m["trace"],m["new_chat"],m["chat"])
def summary(m):return dict(compact(m),new_chat=m["new_chat"])
def main():
 p=argparse.ArgumentParser();p.add_argument("--warm",type=Path,required=True);p.add_argument("--mode",choices=("language","balanced"),required=True);p.add_argument("--steps",type=int,default=12000);a=p.parse_args()
 if not 100<=a.steps<=20000:p.error("bounded steps required")
 torch.set_num_threads(4);torch.manual_seed(7801);rng=random.Random(7801 if a.mode=="language" else 7802)
 m,ck=native.load(a.warm);base_hash=hashlib.sha256(Path("seed/best.pt").read_bytes()).hexdigest()
 if ck.get("lineage",{}).get("base_sha256")!=base_hash:raise ValueError("warm lineage mismatch")
 dev,test=split();blocked={p for _,p,_ in dev+test}
 base_dev=full(m,dev,DEV);base_test=full(m,test,FRESH)
 print("WARM BASELINE",json.dumps(summary(base_test)),flush=True)
 ctx=m.config["context"];chat=language_rows(ctx);code=code_rows(ctx)
 opt=torch.optim.AdamW(m.parameters(),lr=.00015)
 out=Path("runs78")/a.mode;out.mkdir(parents=True,exist_ok=False)
 best={k:v.detach().clone() for k,v in m.state_dict().items()};best_key=rank(base_dev,base_dev,a.mode);best_step=0;started=time.monotonic()
 def save_candidate():
  native.save({"config":m.config,"model":best,"step":ck["step"]+best_step,"validation_loss":None,"lineage":ck["lineage"],"warm_sha256":hashlib.sha256(a.warm.read_bytes()).hexdigest(),"strategy":a.mode},out/"candidate.pt")
 save_candidate()
 for step in range(1,a.steps+1):
  m.train();opt.zero_grad(set_to_none=True)
  n,h=(6,10) if a.mode=="language" else (10,6)
  batch=batch_reasoning(rng,n,ctx,blocked,"direct",step,a.steps)+rng.choices(chat,k=h)+rng.choices(code,k=4)
  loss=native.loss(m,*pack(batch))
  if not torch.isfinite(loss):raise ValueError("nonfinite loss")
  loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.);opt.step()
  if step%500==0 or step==a.steps:
   observed=full(m,dev,DEV);k=rank(observed,base_dev,a.mode)
   if k>best_key:
    best_key=k;best_step=step;best={k:v.detach().clone() for k,v in m.state_dict().items()};save_candidate()
   print("STEP",a.mode,step,"loss",float(loss.detach()),json.dumps(summary(observed)),flush=True)
   (out/"progress.json").write_text(json.dumps({"step":step,"selected_step":best_step,"dev":summary(observed)},indent=2)+"\n")
 m.load_state_dict(best);result=full(m,test,FRESH)
 gate=result["trace"]>=base_test["trace"] and result["code"]>=base_test["code"] and result["syntax"]==8 and result["smoke"]==4 and result["chat"]>=8 and result["new_chat"]>=8
 report={"mode":a.mode,"steps":a.steps,"selected_step":best_step,"parameters":count(m),"warm_baseline":base_test,"test":result,"passed":gate,"seconds":time.monotonic()-started,"scope":"Continuation of selected v75 curriculum candidate; existing held-out arithmetic suite retained, novel authored English wording reserved for final evaluation. No broad intelligence claim or auto-activation."}
 (out/"report.json").write_text(json.dumps(report,indent=2)+"\n");print("RESULT",a.mode,json.dumps(summary(result)),"gate",gate,flush=True)
if __name__=="__main__":main()
