import unittest, ast
from synthesis65 import describe,run,source,synthesize

class SynthesisTests(unittest.TestCase):
    def test_nested(self):
        x=describe('sum squares of even values in items using loop')
        self.assertEqual(run(x['program'],[-4,-3,2,1]),20)
        self.assertTrue(any(isinstance(n,ast.For) for n in ast.walk(ast.parse(x['code']))))
    def test_empty_product(self):
        self.assertEqual(run(['filter:positive','product'],[-2,0]),1)
    def test_empty_count(self):
        self.assertEqual(run(['count'],[]),0)
    def test_unsupported(self):
        self.assertIsNone(describe('solve arbitrary graph shortest paths'))
    def test_injection(self):
        self.assertIsNone(describe('sum values in x; import os'))
    def test_bad_name(self):
        self.assertIsNone(describe('sum values in class'))
    def test_reserved(self):
        self.assertIsNone(describe('sum values in sum'))
    def test_bad_data(self):
        for x in ([True],[101],[0]*17):
            with self.assertRaises(ValueError): run(['sum'],x)
    def test_terminal(self):
        with self.assertRaises(ValueError): source(['sum','sum'])
        with self.assertRaises(ValueError): run(['sum','count'],[1])
    def test_synthesis(self):
        cases=[([1,2,3],5),([-2,4,0],8),([1],0),([],0)]
        p=synthesize(cases)
        # This example set is deliberately inconsistent with some simple rules.
        self.assertFalse(p['verified'])
        if p['program'] is not None:
            for a,b in cases: self.assertEqual(run(p['program'],a),b)
        found=synthesize([([1,2,3],6),([2],2)])
        self.assertEqual(found['status'],'candidate')
        self.assertFalse(found['verified'])
        self.assertIsNotNone(found['program'])
        self.assertEqual(found['code'],source(found['program']))
        for a,b in ([([1,2,3],6),([2],2)]):
            self.assertEqual(run(found['program'],a),b)
    def test_ambiguous(self):
        r=synthesize([([1],1),([1,1],2)])
        self.assertEqual(r['status'],'candidate');self.assertFalse(r['verified'])
    def test_impossible(self):
        r=synthesize([([1],2),([1],3)],max_steps=2)
        self.assertIsNone(r['program'])
    def test_bounds(self):
        with self.assertRaises(ValueError): synthesize([([],0)],max_steps=5)
    def test_no_execution(self):
        with self.assertRaises(ValueError): source(['unknown'])

if __name__=='__main__': unittest.main()
