import unittest
from code_gate69 import verify, SPECS

class GateTests(unittest.TestCase):
    def check(self,i,body):
        n,args,cases=SPECS[i]
        return verify('def '+n+'('+', '.join(args)+'):\n    return '+body,n,args,cases)
    def test_valid_add(self): self.assertTrue(self.check(0,'x+y'))
    def test_undefined_name(self): self.assertFalse(self.check(0,'x+sy'))
    def test_wrong_math(self): self.assertFalse(self.check(0,'x-y'))
    def test_total(self): self.assertTrue(self.check(1,'sum(records)'))
    def test_sort(self): self.assertTrue(self.check(2,'sorted(array)'))
    def test_bool_type(self):
        self.assertTrue(self.check(3,'bool(array)'))
        self.assertFalse(self.check(3,'len(array)'))
    def test_size_typo(self): self.assertFalse(self.check(4,'len(elents)'))
    def test_absolute(self): self.assertTrue(self.check(5,'[abs(x) for x in lengths]'))
    def test_odd(self): self.assertTrue(self.check(6,'[x for x in sequence if x%2 != 0]'))
    def test_even_instead(self): self.assertFalse(self.check(6,'[x for x in sequence if x%2 == 0]'))
    def test_strip(self): self.assertTrue(self.check(7,'address.strip()'))
    def test_wrong_strip(self): self.assertFalse(self.check(7,'addres.strip()'))
    def test_no_execution(self): self.assertFalse(self.check(0,"__import__('os').system('echo unsafe')"))
    def test_extra_statement(self): self.assertFalse(self.check(0,'x+y\nprint(1)'))
    def test_decorator(self):
        self.assertFalse(verify('@anything\ndef add(x,y): return x+y','add',('x','y'),SPECS[0][2]))
    def test_comprehension_budget(self): self.assertFalse(self.check(5,'[abs(x) for x in lengths for y in lengths]'))

    def test_unvisited_unsupported_branch(self):
        for body in ("x+y if True else __import__('os')",
                     "x+y if True else missing",
                     "x+y if True else (lambda: 1)()",
                     "x+y if True else x**2",
                     "x+y if True else [a for a in [] for b in []]"):
            self.assertFalse(self.check(0,body),body)
    def test_empty_comprehension_does_not_hide_unknown_name(self):
        self.assertFalse(verify('def f(a): return [missing for x in a]','f',('a',),[(([],),[])]))
    def test_lazy_arithmetic_still_supported(self):
        self.assertTrue(verify('def f(a): return a and 1//a','f',('a',),[((0,),0)]))
    def test_comprehension_scope(self):
        self.assertFalse(verify('def f(a): return [x for x in a] if True else x','f',('a',),[(([1],),[1])]))
        self.assertTrue(verify('def f(a): return [x*2 for x in [y+1 for y in a]]','f',('a',),[(([1,2],),[4,6])]))
    def test_hardcoded_case_table_rejected(self):
        table='def add(x, y):\n    return 0 if x==0 and y==0 else (5 if x==1 and y==4 else (1 if x==-2 and y==3 else (-1 if x==8 and y==-9 else -11)))\n'
        n,args,cases=SPECS[0]
        self.assertFalse(verify(table,n,args,cases))
        strip_table="def clean_strip(address):\n    return '' if address=='' else ('a' if address==' a ' else ('ab c' if address=='  ab c\\t' else ('no space' if address=='no space' else '')))\n"
        n,args,cases=SPECS[7]
        self.assertFalse(verify(strip_table,n,args,cases))
    def test_custom_spec_not_overconstrained(self):
        self.assertTrue(verify('def add(x, y): return x - y','add',('x','y'),[((1,4),-3)]))
    def test_long_arithmetic_not_treated_as_table(self):
        expr='+'.join(['1']*13)
        self.assertTrue(verify('def f(a): return a + '+expr,'f',('a',),[((0,),13)]))
    def test_literal_table_bound_still_rejects_custom_spec_table(self):
        table='def f(x, y):\n    return 0 if x==0 and y==0 else (5 if x==1 and y==4 else (1 if x==-2 and y==3 else (-1 if x==8 and y==-9 else -11)))\n'
        cases=[((0,0),0),((1,4),5),((-2,3),1),((8,-9),-1),((3,5),-11)]
        self.assertFalse(verify(table,'f',('x','y'),cases))
        self.assertFalse(verify('def f(a): return ['+','.join(['1']*13)+']','f',('a',),[((0,),[1]*13)]))
