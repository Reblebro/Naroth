import random,unittest
from parallel_train75 import problem,split,batch_reasoning
import native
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
        rows=list(batch_reasoning(random.Random(7),100,384,blocked,"curriculum",1,12000))
        self.assertEqual(len(rows),100)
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
if __name__=="__main__":unittest.main()
