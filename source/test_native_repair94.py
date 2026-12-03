import unittest,random
import native_repair94 as m
class MillionTests(unittest.TestCase):
    def test_budget(self):
        self.assertEqual(sum(m.batches(m.STEPS,m.SHARDS))*m.BATCH,1_000_000)
    def test_all_shapes(self):
        for i,k in enumerate(m.SITES):
            b,t,s,v,h=m.fixture(random.Random(i),"test",3,i)
            self.assertEqual(len(m.r.sites(t)),k)
            self.assertEqual(sum(x!=y for x,y in zip(m.r.signature(b),m.r.signature(t))),3)
            self.assertEqual(len({xy for xy,_ in s+v+h}),32)
            self.assertTrue(m.gate.verify(m.r.render(t),*m.r92.parse(m.r.render(t))[1:],s+v+h))
    def test_training_batch(self):
        x,y,mask=m.r.training_data(m.fixtures("train",12,6,(1,2,3),(0,1,2,3,4,5)))
        self.assertEqual(x.shape[0],12)
        self.assertTrue((y.sum(-1)>0).all())
if __name__=="__main__":unittest.main()
