import unittest
import function_flow as flow

class ConditionalFlow(unittest.TestCase):
    def check(self,body,value,control):
        r=flow.analyze(body,'main')
        self.assertEqual(r['value_inputs'],value)
        self.assertEqual(r['control_inputs'],control)
        self.assertEqual(set(r['return_inputs']),set(value+control))
        self.assertFalse(r['executed'])
        self.assertTrue(all(i<n['id'] for n in r['nodes'] for i in n['inputs']))
        return r
    def test_ternary(self):
        self.check('def main(p,x,y):\n return x if p else y',['x','y'],['p'])
    def test_branch_join(self):
        self.check('def main(p,x,y):\n if p:\n  z=x\n else:\n  z=y\n return z',['x','y'],['p'])
    def test_no_else(self):
        self.check('def main(p,x,y):\n z=x\n if p:\n  z=y\n return z',['x','y'],['p'])
    def test_discarded_branch(self):
        self.check('def main(p,x,y):\n if p:\n  z=x\n else:\n  z=y\n return y',['y'],[])
    def test_overwrite(self):
        self.check('def main(p,x,y):\n if p:\n  z=x\n else:\n  z=y\n z=x\n return z',['x'],[])
    def test_same_node(self):
        self.check('def main(p,x):\n return x if p else x',['x'],[])
    def test_helper(self):
        self.check('def h(x,y,p):\n return x if p>0 else y\ndef main(a,b,c):\n return h(b,c,a)',['b','c'],['a'])
    def test_nested(self):
        self.check('def main(p,q,x,y,z):\n return (x if q else y) if p else z',['x','y','z'],['p','q'])
    def test_both_roles(self):
        self.check('def main(p,x):\n return p if p>0 else x',['p','x'],['p'])
    def test_nested_predicate(self):
        self.check('def main(p,q,r,x,y):\n return x if (q if p else r) else y',['x','y'],['p','q','r'])
    def test_compare_result(self):
        self.check('def main(x,y):\n return x<=y',['x','y'],[])
    def test_unbound(self):
        with self.assertRaises(ValueError):flow.analyze('def main(p,x):\n if p:\n  z=x\n return z','main')
    def test_nested_shadow(self):
        with self.assertRaises(ValueError):flow.analyze('def h(x):\n return x\ndef main(p,x):\n z=h(x)\n if p:\n  h=x\n return z','main')
    def test_unreachable_unsupported(self):
        with self.assertRaises(ValueError):flow.analyze('def main(p,x):\n return x if p else open(x)','main')
    def test_unsupported_statements(self):
        for src in ['def main(p,x):\n if p:\n  return x\n return 0','def main(p,x):\n while p:\n  x=x+1\n return x','def main(p,x):\n if p:\n  x=x+1 # type: int\n return x']:
            with self.subTest(src=src),self.assertRaises(ValueError):flow.analyze(src,'main')
    def test_chained_compare(self):
        with self.assertRaises(ValueError):flow.analyze('def main(x,y,z):\n return x<y<z','main')
if __name__=='__main__':unittest.main()
