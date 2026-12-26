import unittest
from code_gate69 import verify

class BoundaryTests(unittest.TestCase):
    def check(self,expr,args,values,expected):
        return verify('def f('+','.join(args)+'):\n    return '+expr,'f',args,[(values,expected)])
    def test_arity(self):
        self.assertFalse(self.check('a',('a',),(1,2),1))
        self.assertFalse(self.check('a',('a','b'),(1,),1))
    def test_recursive_type(self):
        self.assertFalse(self.check('a',('a',),([True],),[1]))
        self.assertFalse(self.check('a',('a',),([[False]],),[[0]]))
    def test_floor_negative(self):self.assertTrue(self.check('a//b',('a','b'),(-7,3),-3))
    def test_short_circuit(self):self.assertTrue(self.check('a and 1//a',('a',),(0,),0))
    def test_ternary(self):self.assertTrue(self.check('a if a>0 else -a',('a',),(-3,),3))
    def test_comparison_chain(self):self.assertTrue(self.check('-1<a<5',('a',),(2,),True))
    def test_slice(self):self.assertTrue(self.check('a[::-1]',('a',),([1,2,3],),[3,2,1]))
    def test_index_error(self):self.assertFalse(self.check('a[9]',('a',),([1],),1))
    def test_large_comprehension(self):self.assertTrue(self.check('[x+1 for x in a]',('a',),(list(range(128)),),list(range(1,129))))
    def test_explicit_bound(self):self.assertFalse(self.check('a',('a',),([0]*129,),[0]*129))
    def test_nested(self):self.assertTrue(self.check('[x*2 for x in [y+1 for y in a]]',('a',),([1,2],),[4,6]))
    def test_host_object(self):
        class Trap:
            def __bool__(self):raise AssertionError('executed user object')
        self.assertFalse(self.check('bool(a)',('a',),(Trap(),),True))
    def test_unsupported_call(self):self.assertFalse(self.check('a.swapcase()',('a',),('hi',),'HI'))
