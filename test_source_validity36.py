"""Regression tests for real validator false acceptances; never execute source."""
import unittest
import behavior as b
import calculation_review as cr

INVALID = (
    ('f', 'def f(__debug__):\n return __debug__'),
    ('f', 'def f(x):\n __debug__=x\n return __debug__'),
    ('f', 'def f(x):\n for __debug__ in range(2):\n  x=x+1\n return x'),
    ('__debug__', 'def __debug__(x):\n return x'),
)
METADATA = (
    ('f','def f(x): # type: (int) -> int\n return x'),
    ('f','def f(x):\n y=x # type: int\n return y'),
    ('f','def f(x):\n for i in range(2): # type: int\n  x=x+1\n return x'),
    ('f','def f(\n x, # type: int\n):\n return x'),
)
VALID = (
    ('f','def f(x):\n return x+1',4),
    ('f','def f(x):\n y=x+1 # ordinary comment\n return y',4),
    ('f','def f(x):\n for i in range(2):\n  x=x+1\n return x',5),
    ('f','def f(x):\n if x>0:\n  return x\n return -x',3),
)
class SourceValidity(unittest.TestCase):
    def test_invalid_python_bindings(self):
        for name, source in INVALID:
            with self.subTest(source=source):
                with self.assertRaises(SyntaxError):compile(source,'<fixed test fixture>','exec')
                with self.assertRaises(b.Unsupported):cr.parse(source,name,literal_loops=True)
    def test_scalar_invalid_signature(self):
        for name,source in (INVALID[0],INVALID[3]):
            with self.subTest(source=source), self.assertRaises(b.Unsupported):b.parse_function(source,name)
    def test_metadata_rejected(self):
        for name,source in METADATA:
            with self.subTest(source=source), self.assertRaises(b.Unsupported):cr.parse(source,name,literal_loops=True)
    def test_scalar_metadata_rejected(self):
        for name,source in (METADATA[0],METADATA[3]):
            with self.subTest(source=source), self.assertRaises(b.Unsupported):b.parse_function(source,name)
    def test_valid_programs_still_supported(self):
        for name,source,expected in VALID:
            with self.subTest(source=source):
                compile(source,'<fixed test fixture>','exec')
                self.assertEqual(cr.evaluate(cr.parse(source,name,literal_loops=True),[3]),{'value':expected})
    def test_reject_invalid_review_candidate(self):
        with self.assertRaises(b.Unsupported):
            cr.review('def f(x):return x-1',INVALID[1][1],'def f(x):return x','f',[[0,1,2]])
    def test_reject_invalid_review_reference(self):
        with self.assertRaises(b.Unsupported):
            cr.review('def f(x):return x-1','def f(x):return x',INVALID[1][1],'f',[[0,1,2]])
    def test_ordinary_scalar_comment(self):
        self.assertEqual(b.evaluate('def f(x):\n return x+1 # normal comment',{'function':'f','cases':[{'args':[3],'expected':4}]})['status'],'pass')
