import unittest
import autogenesis_train104 as t
class Tests(unittest.TestCase):
    def test_decoder(self):
        self.assertEqual(t.safe(t.convert("E:both(ge(v,3),lt(v,7))",{"v"}),{"v":5}),True)
        for x in ("__import__('os')","E:open('x')","E:both(1)","E:foo(v)","E:v.__class__"):
            with self.assertRaises((ValueError,SyntaxError)):t.convert(x,{"v"})
    def test_dataset(self):
        a=t.dataset("train");b=t.dataset("dev");self.assertEqual((len(a),len(b)),(1152,48));self.assertFalse({tuple(r["semantic"]) for r in a}&{tuple(r["semantic"]) for r in b})
        for arm in t.ARMS:
            x,y=t.batch(a[:8],arm);self.assertEqual(x.shape,y.shape);self.assertTrue((y!=-100).any())
if __name__=="__main__":unittest.main()
