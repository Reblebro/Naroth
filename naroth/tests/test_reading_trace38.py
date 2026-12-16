import unittest
import reading_trace as r
import code_reading as c
class Trace(unittest.TestCase):
    def test_fresh_choices(self):
        rows=c.examples(360,3804,'test')
        self.assertEqual(len(rows),360)
        for p,e,k in rows:self.assertEqual(r.answer(p),e)
    def test_alias(self):
        d=r.trace('def f(a,b):\n x=a\n y=x\n return y');self.assertEqual(d['returned']['name'],'a')
    def test_reassignment(self):
        d=r.trace('def f(a,b):\n x=a\n y=x\n x=b\n return y');self.assertEqual(d['returned']['name'],'a')
    def test_helper_unknown(self):
        d=r.trace('def f(a):\n x=helper(a)\n return x');self.assertEqual(d['returned']['semantics'],'unknown');self.assertFalse(d['executed'])
    def test_operation_dependencies(self):
        d=r.trace('def f(a,b):\n x=a+b\n return x*2');self.assertEqual(d['returned']['name'],'multiply');self.assertEqual({x['name'] for x in d['dependencies'] if x['kind']=='input'},{'a','b'})
    def test_rejected(self):
        for s in ('def f(a):\n if a: return a\n return 0','def f(a):\n return b','def f(a):\n return a.value','def f(a):\n return a()','def f(a=1):\n return a','def f(a):\n return a\nprint(1)'):
            with self.subTest(s=s),self.assertRaises(ValueError):r.trace(s)
    def test_shared_graph(self):
        s='def f(a):\n x=a\n'+' x=x+x\n'*25+' return x';d=r.trace(s);self.assertLessEqual(len(d['dependencies']),26)
    def test_invalid_binding(self):
        with self.assertRaises(ValueError):r.trace('def f(__debug__):\n return __debug__')
if __name__=='__main__':unittest.main()
