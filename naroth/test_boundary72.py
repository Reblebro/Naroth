import io,json,os,sys,tempfile,unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from code_gate69 import verify
import code_gate69 as gate
import boundary_search72 as b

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
    def test_cases_and_search_cover_frontier(self):
        groups=list(b.cases())
        names=[name for name,_ in groups]
        self.assertEqual(names,['comprehension_length','negative_literals','integer_constant_magnitude','division','conditional','short_circuit','chained_comparison','index_and_slice','list_literal','min_max','nested_expression_depth','wrong_arity','recursive_type_mismatch','out_of_bounds_index','nested_composition'])
        for name,stream in groups:
            first=next(iter(stream))
            self.assertEqual(len(first),6,name)
            self.assertIsInstance(first[0],int)
            self.assertIsInstance(first[2],tuple)
            self.assertIsInstance(first[3],tuple)
            self.assertIsInstance(first[5],bool)
        results=b.search(gate)
        self.assertEqual(set(results),set(names))
        for result in results.values():
            self.assertIn(result['outcome'],{'boundary','exploration_ceiling'})
            self.assertGreaterEqual(result['checks'],1)
        self.assertEqual(results['wrong_arity']['outcome'],'exploration_ceiling')
        self.assertEqual(results['out_of_bounds_index']['outcome'],'exploration_ceiling')
    def test_cli_writes_frontier_report(self):
        folder=tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(folder.cleanup)
        previous=os.getcwd()
        try:
            os.chdir(folder.name)
            out=io.StringIO()
            with patch.object(sys,'argv',['boundary_search72.py']),redirect_stdout(out):
                b.main()
            self.assertTrue(out.getvalue().startswith('FRONTIER '))
            report=json.loads(Path('boundary-report.json').read_text())
            self.assertEqual(report['baseline'],b.BASE)
            self.assertIn('comprehension_length',report['improved'])
            self.assertEqual(report['regressed'],[])
        finally:os.chdir(previous)
