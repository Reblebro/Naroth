import unittest,ast
from pathlib import Path
import logos_repair101 as r
class CapContractTests(unittest.TestCase):
    def test_cases(self):
        self.assertEqual(r.expected({"MemAvailable":5000},"1000",None),{"limit":1000,"available":1000})
        self.assertEqual(r.expected({},"1000",None),{"limit":1000})
        self.assertEqual(r.expected({"MemAvailable":4},"max",None),{"available":4})
    def test_scoped_edit(self):
        source=Path("hardware.py").read_text()
        result=r.rewrite(source,"min(available,limit) if limit is not None and available is not None else available")
        self.assertEqual(len(result.splitlines()),len(source.splitlines()))
        self.assertEqual(sum(a!=b for a,b in zip(source.splitlines(),result.splitlines())),1)
        ast.parse(result)
        for x in ("__import__('os')","available.__class__","[1]","open('x')"):
            with self.subTest(x=x),self.assertRaises(ValueError):r.rewrite(source,x)
if __name__=="__main__":unittest.main()
