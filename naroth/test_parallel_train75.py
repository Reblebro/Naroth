import random,unittest
from parallel_train75 import problem,split,batch_reasoning,evaluate,ranking,passes,HELD_OUT,SMOKE
import torch,native
class Training(unittest.TestCase):
    def test_splits(self):
        a,b=split()
        self.assertEqual(len(a),72)
        self.assertEqual(len(b),144)
        self.assertEqual(len({p for _,p,_ in a+b}),216)
        for level in (1,2,3):
            self.assertEqual(sum(x[0]==level for x in b),48)
    def test_curriculum(self):
        dev,test=split();blocked={p for _,p,_ in dev+test}
        rows=batch_reasoning(random.Random(7),100,384,blocked,"curriculum",1,12000)
        for r,s in rows:
            p=native.decode(r[1:s+1])
            self.assertNotIn(p,blocked)
            self.assertLessEqual(p.count("."),3)
    def test_exact_oracle(self):
        rng=random.Random(75)
        for level in (1,2,3):
            for _ in range(100):
                p,a=problem(rng,level)
                clauses=p.split(". ")
                v=int(clauses[0].split()[-1]);trace=[]
                for c in clauses[1:-1]:
                    n=int(c.split()[-1])
                    if c.startswith("Add"):v+=n
                    elif c.startswith("Subtract"):v-=n
                    else:v*=n
                    trace.append(v)
                self.assertEqual(a," "+", ".join(map(str,trace))+".")
    def test_evaluate_ranking_and_passes_with_small_model(self):
        torch.set_num_threads(1);torch.manual_seed(5)
        m=native.Seth(context=192,dim=16,heads=2,layers=1)
        dev,_=split()
        result=evaluate(m,dev[:1])
        self.assertEqual(result['total'],1)
        self.assertEqual(sum(v['total'] for v in result['levels'].values()),1)
        self.assertEqual(len(result['examples']),1)
        self.assertEqual(len(result['chat_details']),len(HELD_OUT))
        self.assertEqual(len(result['smoke_details']),len(SMOKE))
        self.assertEqual(result['code'],sum(x['behavior'] for x in result['code_details']))
        self.assertEqual(result['syntax'],sum(x['syntax'] for x in result['code_details']))
        self.assertEqual(result['chat'],sum(x['pass'] for x in result['chat_details']))
        self.assertEqual(result['smoke'],sum(x['pass'] for x in result['smoke_details']))
        base=result
        self.assertEqual(ranking(result,base),(True,result['trace'],result['levels']['3']['correct'],result['chat'],result['smoke'],result['code']))
        good=dict(result,trace=base['trace']+1,code=base['code'],syntax=8,chat=8,smoke=4,
                  levels={'1':{'correct':38},'2':{'correct':24},'3':{'correct':19}})
        self.assertTrue(passes(good,base))
        self.assertFalse(passes(dict(good,trace=base['trace']),base))
if __name__=="__main__":unittest.main()
