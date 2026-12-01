import sys,os,json,unittest
os.dup2(1,2)
sys.path[:0]=["/work","/checks"]
r=unittest.TextTestRunner(verbosity=0).run(unittest.defaultTestLoader.loadTestsFromName("test_crash_frames45"))
print("SETH_CHECKS "+json.dumps(dict(suite="regression",tests=2,passed=r.wasSuccessful(),count=r.testsRun)),flush=True)
raise SystemExit(not r.wasSuccessful())
