"""Matched synthetic public calibration, not natural defects or holdout.

Same fresh candidate pool, budget and observations for cold and memory arms.
Only the abstract prior evidence is transferred; no old source or answer.
"""
import json,tempfile,unittest
from pathlib import Path
import autogenesis_ledger104 as l
import continuance_discovery110 as d
import genesis_cogs105 as g
import topics
from test_continuance110_discovery import BASE,IMAGE,trusted_observer

def make(root,name,bound,args,expected):
    root.mkdir()
    (root/"waypoints.py").write_text(f"def {name}(n):\n    return n > {bound}\n")
    return dict(format=d.FORMAT,goal="Public comparison boundary calibration",
                scope=["waypoints.py"],dependencies=[],attempts=8,
                public=[dict(module="waypoints",api=name,args=[x],expected=y) for x,y in zip(args,expected)])

def record(db,path,result):
    c=result["contract"];sources=result["sources"]
    spec=dict(format="naroth-dev-task-v1",repo="Reblebro/Naroth",base=BASE,
              target="calibration-"+g.digest(c)[:24],source_sha256=g.digest([c,sources]),
              policy_sha256="a"*64,model_sha256=["0"*64],sandbox=IMAGE,budget_seconds=90,priority=1)
    task=l.submit(db,spec)
    events=dict(reproduced=dict(contract=c,baseline=result["baseline"],sources=sources),
                planned=dict(graph=result["graph_sha256"]),
                proposed=dict(operations=result["allowed"]),
                tested={k:result[k] for k in ("attempts","selected","status","reason","controls","memory")})
    for stage,receipt in events.items():
        actual,n=l.begin(db,task);assert actual==stage;l.finish(db,task,stage,n,receipt)
    ids=d.remember(path,task,events)
    stage,n=l.begin(db,task);assert stage=="awaiting_review"
    l.finish(db,task,stage,n,dict(causal_waypoints=ids))
    return task,ids

class CausalMemory(unittest.TestCase):
    def test_matched_transfer_and_contradiction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/"waypoints.sqlite"
            with l.connect(root/"tasks.sqlite") as db:
                train=make(root/"train","origin",2,[1,2,3],[False,True,True])
                result=d.search(root/"train",train,BASE,IMAGE,trusted_observer)
                self.assertEqual(result["status"],"public_candidate")
                self.assertEqual(len(result["attempts"]),5)
                task,ids=record(db,path,result)
                self.assertEqual(len(ids),5)
                patterns,state=d.read_memory(path,db)
                self.assertEqual(state,"loaded")
                self.assertEqual(len(patterns),5)
                # Content-addressed idempotence, with no old code/answer values.
                _,_,events,_=l.task(db,task)
                self.assertEqual(d.remember(path,task,events),ids)
                for p in patterns:
                    self.assertEqual(set(p["pattern"]),{"schema","task","contract","tested","attempt","polarity","signature","symptoms","source","inputs","authority"})
                    self.assertNotIn("replacement",g.canonical(p))
                cold_count=warm_count=0
                for i,bound in enumerate((20,40,60,80)):
                    where=root/("matched"+str(i))
                    spec=make(where,"different"+str(i),bound,[bound-1,bound,bound+1],[False,True,True])
                    cold=d.search(where,spec,BASE,IMAGE,trusted_observer)
                    warm=d.search(where,spec,BASE,IMAGE,trusted_observer,memory=patterns)
                    self.assertEqual(cold["allowed"],warm["allowed"])
                    self.assertEqual(cold["selected"]["operations"],warm["selected"]["operations"])
                    self.assertEqual(cold["status"],warm["status"])
                    self.assertEqual(warm["attempts"][0]["ranking"]["status"],"supported")
                    cold_count+=len(cold["attempts"]);warm_count+=len(warm["attempts"])
                self.assertEqual((cold_count,warm_count),(20,4))
                print("W2_MEMORY_MATCHED "+json.dumps(dict(tasks=4,cold_attempts=cold_count,memory_attempts=warm_count,success_both=4,synthetic=True,independent=False)),flush=True)
                # A distinct observed failure contradicts the preferred
                # operator under the same abstract symptom and operand roles.
                other=make(root/"contradiction","counter",8,[6,7,8,9],[True,False,True,True])
                fail=d.search(root/"contradiction",other,BASE,IMAGE,trusted_observer,memory=patterns)
                self.assertEqual(fail["status"],"abstained")
                self.assertTrue(any(x["ranking"]["status"]=="supported" and x["status"]=="rejected" for x in fail["attempts"]))
                record(db,path,fail)
                patterns,state=d.read_memory(path,db)
                spec=make(root/"new","future",100,[99,100,101],[False,True,True])
                result=d.search(root/"new",spec,BASE,IMAGE,trusted_observer,memory=patterns)
                self.assertEqual(result["status"],"public_candidate")
                self.assertEqual(result["memory"]["positive_preferences"],0)
                self.assertGreaterEqual(result["memory"]["contradictions"],1)
                self.assertEqual(result["attempts"][-1]["ranking"]["status"],"conflicted")
                print("W2_MEMORY_CONTRADICTION "+json.dumps(result["memory"]),flush=True)

    def test_same_source_or_inputs_do_not_transfer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/"waypoints.sqlite"
            spec=make(root/"train","origin",2,[1,2,3],[False,True,True])
            result=d.search(root/"train",spec,BASE,IMAGE,trusted_observer)
            with l.connect(root/"tasks.sqlite") as db:
                record(db,path,result);patterns,_=d.read_memory(path,db)
                same=d.search(root/"train",spec,BASE,IMAGE,trusted_observer,memory=patterns)
                self.assertEqual(same["memory"]["positive_preferences"],0)
                renamed=make(root/"renamed","different",2,[1,2,3],[False,True,True])
                same=d.search(root/"renamed",renamed,BASE,IMAGE,trusted_observer,memory=patterns)
                self.assertEqual(same["memory"]["positive_preferences"],0)

    def test_fabricated_waypoint_refused_and_cold_search_survives(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/"waypoints.sqlite"
            spec=make(root/"train","origin",2,[1,2,3],[False,True,True])
            result=d.search(root/"train",spec,BASE,IMAGE,trusted_observer)
            with l.connect(root/"tasks.sqlite") as db:
                record(db,path,result);patterns,_=d.read_memory(path,db)
                fake=dict(patterns[0]["pattern"],polarity="supports" if patterns[0]["pattern"]["polarity"]=="disconfirms" else "disconfirms")
                topics.note(path,d.MEMORY_TOPIC,"finding","Fabricated",g.canonical(fake))
                loaded,state=d.read_memory(path,db)
                self.assertEqual((loaded,state),([],"refused"))
                cold=d.search(root/"train",spec,BASE,IMAGE,trusted_observer,memory=loaded)
                self.assertEqual(cold["status"],"public_candidate")
                self.assertEqual(len(cold["attempts"]),5)

if __name__=="__main__":unittest.main()
