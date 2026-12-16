import tempfile, unittest
from pathlib import Path
import hardware
class HardwareRefactorTests(unittest.TestCase):
    def test_memory_values_malformed(self):
        self.assertEqual(hardware.memory_values('MemTotal: 20 kB\nMemAvailable: bad kB\nMemFree: 7 kB'),{'MemTotal':20480})
        self.assertEqual(hardware.memory_values('MemTotal: -2 kB'),{})
    def test_memory_values_units_and_shapes(self):
        self.assertEqual(hardware.memory_values('MemAvailable: 17 kB'),{'MemAvailable':17408})
        self.assertEqual(hardware.memory_values('MemTotal:\t4096\tkB'),{'MemTotal':4194304})
        self.assertEqual(hardware.memory_values('MemTotal: 17 MB\nMemAvailable: 17'),{})
        self.assertEqual(hardware.memory_values('MemTotal: 17 KB\nMemAvailable: 3 bytes'),{})
        self.assertEqual(hardware.memory_values('MemTotal: 9 kB extra'),{})
        self.assertEqual(hardware.memory_values('MemFree: 9 kB'),{})
        self.assertEqual(hardware.memory_values('MemTotal: 10 kB\nMemAvailable: 2 kB'),{'MemTotal':10240,'MemAvailable':2048})

    def test_memory_budget(self):
        self.assertEqual(hardware.memory_budget({'MemAvailable':50},'100','80'),(100,20))
        self.assertEqual(hardware.memory_budget({'MemAvailable':5},'100','80'),(100,5))
        self.assertEqual(hardware.memory_budget({},'100','120'),(100,0))
        self.assertEqual(hardware.memory_budget({'MemAvailable':5},'max','80'),(None,5))
        self.assertEqual(hardware.memory_budget({},'²','80'),(None,None))
    def test_power_sources(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name,fields in [('BAT0',{'type':'Battery','status':'Discharging','capacity':'42'}),('AC',{'type':'Mains','online':'0'}),('UNKNOWN',{'type':'Other'})]:
                p=root/name;p.mkdir()
                for k,v in fields.items():(p/k).write_text(v)
            self.assertEqual(hardware.power_sources(root),([{'name':'BAT0','status':'Discharging','percent':'42'}],[{'name':'AC','online':'0'}]))
