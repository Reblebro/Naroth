import random,re,unittest
from transfer79 import problem,datasets,batch_new,short,rank
import native
from native_growth73 import grow,check_identity
class Transfer(unittest.TestCase):
    def test_oracle(self):
        r=random.Random(79)
        for kind in (4,5,6,7):
            for _ in range(100):
                p,a=problem(r,kind);parts=p.split(". ");v=int(parts[0].split()[-1]);trace=[]
                for s in parts[1:-1]:
                    if s.startswith("If"):
                        x,b,c=map(int,re.findall(r"-?\d+",s));v=v+b if v>x else v-c
                    else:
                        b=int(s.split()[-1]);v=v+b if s.startswith("Add") else v-b if s.startswith("Subtract") else v*b
                    trace.append(v)
                self.assertEqual(a," "+", ".join(map(str,trace))+".")
    def test_holdout(self):
        d,t=datasets();blocked={p for _,p,_ in d+t}
        self.assertEqual(len(blocked),288)
        for r,s in batch_new(random.Random(3),100,384,blocked,.8):
            self.assertNotIn(native.decode(r[1:s+1]),blocked)
    def test_deeper_identity(self):
        m=native.Seth(context=384,dim=32,heads=4,layers=4)
        n=grow(m,2,2);self.assertEqual(n.config["layers"],6);self.assertEqual(n.config["context"],512)
        self.assertLessEqual(check_identity(m,n),1e-6)
    def test_short_and_rank_reduce_metrics(self):
        old={"levels":{},"trace":8,"total":10,"code":7,"syntax":8,"chat":9,"smoke":4}
        r={"old":old,"new":{"groups":{"4":{"correct":1,"total":1,"final":1}},"correct":1,"total":1,"examples":[]},"fresh_chat":6}
        reduced=short(r)
        self.assertNotIn("examples",reduced["new"])
        self.assertEqual(reduced["new"],{"groups":{"4":{"correct":1,"total":1,"final":1}},"correct":1,"total":1})
        self.assertEqual(rank(r,{"old":old}),(True,True,1,8,6,9))
        self.assertFalse(rank(r,{"old":dict(old,trace=13)})[1])
if __name__=="__main__":unittest.main()
