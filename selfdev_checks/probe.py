"""Independent, owner-controlled probes; mounted read-only outside candidate."""
import json,sys,unittest
sys.path.insert(0,"/work")
import hardware

class Regression(unittest.TestCase):
    def test_existing(self):
        self.assertEqual(hardware.memory_budget({"MemAvailable":50},"100","80"),(100,20))
        self.assertEqual(hardware.memory_budget({"MemAvailable":5},"100","80"),(100,5))
        self.assertEqual(hardware.memory_budget({},"100","120"),(100,0))
        self.assertEqual(hardware.memory_budget({"MemAvailable":5},"max","80"),(None,5))
        self.assertEqual(hardware.memory_budget({},"²","80"),(None,None))
        self.assertEqual(hardware.memory_values("MemTotal: 20 kB\nMemAvailable: bad kB"),{"MemTotal":20480})
        self.assertEqual(hardware.limit_cpu(8,"150000 100000"),2)
    def test_preserve_other_reports(self):
        import build_report,activity_monitor
        r=build_report.analyze(b"src/main.cpp:12:3: error: not declared\n")
        self.assertEqual(r["recognized_lines"],1)
        self.assertEqual(r["categories"],{"undeclared_name":1})
        self.assertEqual(activity_monitor.INTERVAL,1800)

class MemoryCap(unittest.TestCase):
    def test_missing_usage(self):
        for available,cap in ((8000,1000),(12*1024**3,2*1024**3),(100,0)):
            limit,free=hardware.memory_budget({"MemAvailable":available},str(cap),None)
            self.assertEqual(limit,cap)
            self.assertTrue(free is None or 0<=free<=min(available,cap))
    def test_low_host_memory(self):
        limit,free=hardware.memory_budget({"MemAvailable":25},"100",None)
        self.assertEqual(limit,100)
        self.assertTrue(free is None or 0<=free<=25)

class MemoryUnknown(unittest.TestCase):
    def test_malformed_current(self):
        for current in ("bad","-1","²",""):
            limit,free=hardware.memory_budget({"MemAvailable":999},"100",current)
            self.assertEqual(limit,100)
            self.assertTrue(free is None or 0<=free<=100)
    def test_known_usage_heldout(self):
        for cap,used,host in ((1024,800,600),(200,10,30),(500,501,1000),(0,0,9)):
            self.assertEqual(hardware.memory_budget({"MemAvailable":host},str(cap),str(used)),(cap,min(host,max(0,cap-used))))

if __name__=="__main__":
    cls={"regression":Regression,"memory_cap":MemoryCap,"memory_unknown":MemoryUnknown}[sys.argv[1]]
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(cls))
    print('SETH_CHECKS '+json.dumps(dict(suite=sys.argv[1],tests=r.testsRun,passed=r.wasSuccessful())),flush=True)
    raise SystemExit(not r.wasSuccessful())
