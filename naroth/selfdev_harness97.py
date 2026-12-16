"""Trusted runner copied outside the candidate view for each test."""
import importlib,json,os,sys,unittest
# Docker multiplexes stdout and stderr; use one stream so the receipt is atomic.
os.dup2(1,2)
from pathlib import Path
sys.path.insert(0,"/work")
sys.path.insert(0,"/checks")
CONFIG=json.loads((Path(__file__).parent/"cases.json").read_text())
class Cases(unittest.TestCase):
    def test_first(self):self.check(CONFIG["rows"][::2])
    def test_second(self):self.check(CONFIG["rows"][1::2])
    def check(self,rows):
        for module,fn,args,expected in rows:
            with self.subTest(module=module,function=fn,args=args):
                self.assertEqual(getattr(importlib.import_module(module),fn)(*args),expected)
class Regression(unittest.TestCase):
    def run_group(self,module,exclude=()):
        suite=unittest.defaultTestLoader.loadTestsFromModule(importlib.import_module(module))
        tests=[test for group in suite for test in group if test._testMethodName not in exclude]
        self.assertGreater(len(tests),0)
        result=unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(tests))
        self.assertTrue(result.wasSuccessful())
    def run_modules(self,modules):
        for spec in modules:
            self.assertIsInstance(spec,dict)
            self.run_group(spec["name"],tuple(spec.get("exclude",())))
    def test_logs(self):
        modules=CONFIG.get("modules")
        self.assertIsInstance(modules,list);self.assertGreater(len(modules),0)
        self.run_modules(modules[::2])
    def test_build(self):
        self.run_modules(CONFIG["modules"][1::2])
if __name__=="__main__":
    cls=Regression if CONFIG["regression"] else Cases
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(cls))
    print("SETH_CHECKS "+json.dumps(dict(suite="regression",tests=r.testsRun,passed=r.wasSuccessful())),flush=True)
    raise SystemExit(not r.wasSuccessful())
