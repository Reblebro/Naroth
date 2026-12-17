import random,re,unittest
import native
from context80 import KINDS,problem,datasets,context_batch,short,rank,suite,context_score,evaluate_all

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
    def test_context_score_and_evaluate_all_with_small_model(self):
        import torch,parallel_train75,continue78
        torch.set_num_threads(1);torch.manual_seed(5)
        m=native.Seth(context=192,dim=16,heads=2,layers=1)
        cases=suite(8002,1)
        scored=context_score(m,cases)
        self.assertEqual(scored['total'],4)
        self.assertEqual(sum(g['total'] for g in scored['groups'].values()),4)
        self.assertEqual(scored['correct'],sum(g['correct'] for g in scored['groups'].values()))
        self.assertEqual(len(scored['examples']),4)
        old=parallel_train75.split()[0][:1]
        combined=evaluate_all(m,old,cases,continue78.FRESH[:1])
        self.assertEqual(set(combined),{'old','context','fresh_chat'})
        self.assertEqual(combined['old']['total'],1)
        self.assertEqual(combined['context']['total'],4)
        self.assertIn(combined['fresh_chat'],(0,1))
if __name__=="__main__":unittest.main()
