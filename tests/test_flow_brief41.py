import hashlib
import unittest
from flow_brief import brief
import function_flow

SOURCE='''def price(base, discount, member):
    if member:
        result = base - discount
    else:
        result = base
    return result

def invoice(subtotal, discount, member, shipping):
    return price(subtotal, discount, member) + shipping
'''

class FlowBriefTests(unittest.TestCase):
    def test_verbatim(self):
        r=brief(SOURCE,'invoice');self.assertEqual(r['source'],SOURCE)
        self.assertEqual(r['sha256'],hashlib.sha256(SOURCE.encode()).hexdigest())
    def test_roles(self):
        r=brief(SOURCE,'invoice');self.assertEqual(r['value_inputs'],['subtotal','discount','shipping']);self.assertEqual(r['control_inputs'],['member'])
    def test_graph(self):
        a=function_flow.analyze(SOURCE,'invoice');b=brief(SOURCE,'invoice')
        ids={n['id'] for n in b['evidence']+b['input_nodes']}
        self.assertIn(b['return_node'],ids)
        for n in b['evidence']:
            self.assertTrue(set(n['inputs'])<=ids);self.assertEqual(n,a['nodes'][n['id']])
    def test_discard(self):
        s='def helper(a,b):\n    return a+b\ndef f(a,b):\n    x=helper(a,b)\n    return a\n'
        r=brief(s,'f');self.assertEqual(r['value_inputs'],['a']);self.assertEqual(r['omitted_nonreturn_nodes'],1);self.assertFalse(r['calls'][0]['result_in_return_graph'])
    def test_direct_return(self):
        r=brief('def f(x):\n    return x\n','f');self.assertEqual(r['evidence'],[]);self.assertEqual(r['return_node'],0)
    def test_literal(self):
        r=brief('def f(x):\n    return "hello"\n','f');self.assertEqual(r['evidence'][0]['value'],'hello');self.assertEqual(r['return_inputs'],[])
    def test_reject(self):
        with self.assertRaises(ValueError):brief('import os\ndef f(x):\n    return x','f')
    def test_unknown_entry(self):
        with self.assertRaises(ValueError):brief(SOURCE,'missing')
    def test_no_execution(self):
        r=brief('def f(x):\n    return x//0\n','f');self.assertFalse(r['executed']);self.assertIn('Not a correctness proof',r['scope'])
    def test_deterministic(self):self.assertEqual(brief(SOURCE,'invoice'),brief(SOURCE,'invoice'))
