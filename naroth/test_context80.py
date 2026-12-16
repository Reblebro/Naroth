import random,re,unittest
import native
from context80 import KINDS,problem,datasets,context_batch,short,rank

class Context(unittest.TestCase):
    def test_oracle_and_context_bound(self):
        rng=random.Random(80)
        for kind in KINDS:
            for _ in range(100):
                p,a=problem(rng,kind)
                values={}
                question=""
                for line in p.splitlines():
                    m=re.fullmatch(r"User: Remember ([a-z]+) = (\d+)\.",line)
                    if m:values[m[1]]=int(m[2])
                    m=re.fullmatch(r"User: Change ([a-z]+) to (\d+)\.",line)
                    if m:values[m[1]]=int(m[2])
                    if line.startswith("User: What is "):question=line[14:-1]
                names=question.removesuffix(" now").split(" plus ")
                self.assertEqual(a," "+str(sum(values[k] for k in names))+".")
                self.assertLess(len(native.encode(p+a))+1,384)
    def test_disjoint(self):
        d,t,x=datasets()
        blocked={p for _,p,_ in d+t+x}
        self.assertEqual(len(blocked),384)
        for r,s in context_batch(random.Random(5),300,384,blocked,.8):
            self.assertNotIn(native.decode(r[1:s+1]),blocked)
    def test_transfer_values(self):
        _,_,x=datasets()
        for _,p,_ in x:
            self.assertTrue(all(100<=int(n)<=199 for n in re.findall(r"\d+",p)))
    def test_short_and_rank_reduce_metrics(self):
        old={"levels":{},"trace":8,"total":10,"code":7,"syntax":8,"chat":9,"smoke":4,"extra":1}
        r={"old":old,"context":{"groups":{"recall":{"correct":2,"total":2}},"correct":2,"total":2,"examples":[]},"fresh_chat":7}
        reduced=short(r)
        self.assertNotIn("examples",reduced["context"])
        self.assertEqual(reduced["context"],{"groups":{"recall":{"correct":2,"total":2}},"correct":2,"total":2})
        self.assertEqual(reduced["fresh_chat"],7)
        self.assertNotIn("extra",reduced["old"])
        base={"old":dict(old,trace=9,code=6)}
        self.assertEqual(rank(r,base),(True,True,2,8,7))
        self.assertFalse(rank(r,{"old":dict(old,code=8)})[0])
if __name__=="__main__":unittest.main()
