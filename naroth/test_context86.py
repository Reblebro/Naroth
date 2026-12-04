import unittest
import torch
from context86 import Pointer,MAX_RECORDS,encode_batch,predict,read,solve,parse_context,context_answer,reference,train_pointer
from neural76 import facts

def exact_digits():
    x,y=facts()
    return {tuple(a):divmod(b,10) for a,b in zip(x.tolist(),y.tolist())}

class Context86Tests(unittest.TestCase):
    def setUp(self):
        self.m=Pointer()
        # Fixture for controller tests, not evidence of successful learning.
        with torch.no_grad():
            self.m.match.fill_(12);self.m.mismatch.fill_(-12)
            self.m.recency.fill_(5);self.m.absent.fill_(7)
        self.t=exact_digits()

    def test_updates_and_near_collision(self):
        r=[("alpha",1),("alphb",9),("alpha",-300)]
        self.assertEqual(read(self.m,r,["alpha","alphb","other"]),[-300,9,None])

    def test_verifier_abstains(self):
        r=[("alpha",1),("alpha",2)]
        with torch.no_grad():self.m.recency.fill_(-5)
        with self.assertRaises(ValueError):read(self.m,r,["alpha"])

    def test_chain(self):
        r=[("alpha",1000),("beta",10),("gamma",-3)]
        trace,calls=solve(self.m,self.t,r,"alpha",[(0,"beta"),(2,"gamma"),("if","beta","alpha","gamma")])
        self.assertEqual(trace,[1010,-3030,-3027])
        self.assertGreater(calls,0)

    def test_missing(self):
        with self.assertRaises(ValueError):solve(self.m,self.t,[("alpha",1)],"alpha",[(0,"beta")])

    def test_context_parser(self):
        p="User: Remember amber = 100.\nSeth: Noted.\nUser: Remember cedar = 250.\nSeth: Noted.\nUser: Change amber to 9.\nSeth: Updated.\nUser: What is amber plus cedar?\nSeth:"
        self.assertEqual(context_answer(self.m,self.t,p),"259.")
        with self.assertRaises(ValueError):parse_context(p+"\nextra")

    def test_labels(self):
        r=[("x",1),("x",2)]
        _,_,_,y=encode_batch([(r,"x"),(r,"y")])
        self.assertEqual(y.tolist(),[1,MAX_RECORDS])

if __name__=="__main__":unittest.main()
