import unittest
import function_flow as f
class Flow(unittest.TestCase):
    def test_argument_swap(self):
        r=f.analyze('def pick(a,b):\n return a\ndef main(x,y):\n return pick(y,x)','main');self.assertEqual(r['return_inputs'],['y']);self.assertEqual(r['returned']['kind'],'input')
    def test_nested(self):
        r=f.analyze('def sum2(a,b):\n return a+b\ndef scale(v):\n return v*2\ndef main(x,y):\n return scale(sum2(x,y))','main');self.assertEqual(r['return_inputs'],['x','y']);self.assertEqual(r['returned']['owner'],'scale');self.assertEqual(len(r['calls']),2)
    def test_alias(self):
        r=f.analyze('def pick(a,b):\n c=a\n a=b\n return c\ndef main(x,y):\n return pick(x,y)','main');self.assertEqual(r['return_inputs'],['x'])
    def test_unused(self):
        r=f.analyze('def zero(a):\n return 0\ndef main(x):\n return zero(x)','main');self.assertEqual(r['return_inputs'],[]);self.assertEqual(r['returned']['value'],0)
    def test_repeated(self):
        r=f.analyze('def twice(a):\n return a+a\ndef main(x,y):\n a=twice(x)\n b=twice(y)\n return b','main');self.assertEqual(r['return_inputs'],['y']);self.assertEqual(len(r['calls']),2)
    def test_graph_edges(self):
        r=f.analyze('def h(a,b):\n return a*b\ndef main(x,y):\n return h(x+y,y)','main');self.assertTrue(all(i<n['id'] for n in r['nodes'] for i in n['inputs']));self.assertFalse(r['executed'])
    def test_recursive(self):
        with self.assertRaises(ValueError):f.analyze('def a(x):\n return b(x)\ndef b(x):\n return a(x)','a')
    def test_expansion_budget(self):
        s='def h0(x):\n return x+x\n'+''.join(f'def h{i}(x):\n return h{i-1}(x)+h{i-1}(x)\n' for i in range(1,10));
        with self.assertRaisesRegex(ValueError,'limit'):f.analyze(s,'h9')
    def test_invalid(self):
        for s in ['def main(x):\n return unknown(x)','def main(x):\n return x.a','def main(x):\n return y\n y=x','def main(x):\n return x\nprint(1)','def main(x):\n return x\ndef unused(y):\n return open(y)','def main(x):\n y=z\n z=x\n return y','def h(x):\n return x\ndef main(x):\n y=h(x)\n h=x\n return y','def h(x):\n return x\ndef main(x):\n return h(x,x)']:
            with self.subTest(s=s),self.assertRaises(ValueError):f.analyze(s,'main')
    def test_source_size(self):
        with self.assertRaises(ValueError):f.analyze(' '*8193,'main')
if __name__=='__main__':unittest.main()
