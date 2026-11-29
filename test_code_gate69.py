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
