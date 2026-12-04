import unittest
import torch
from binding87 import Pointer,hard_case,stress
from context86 import read,predict,MAX_RECORDS
class BindingTests(unittest.TestCase):
    def test_old_exact_beats_recent_near_match(self):
        r=[("abcdefghijk",11)]+[("abcdefghijl",99)]*23
        for value in (-50.,0.,50.):
            m=Pointer()
            with torch.no_grad():
                for p in m.parameters():p.fill_(value)
            self.assertEqual(read(m,r,["abcdefghijk","abcdefghijl","abcdefghijm"]),[11,99,None])
    def test_latest_duplicate(self):
        m=Pointer()
        self.assertEqual(read(m,[("a",1),("a",2),("b",4),("a",7)],["a","b","c"]),[7,4,None])
    def test_padding(self):
        self.assertEqual(predict(Pointer(),[("a",4)],["aa"]),[MAX_RECORDS])
    def test_stress(self):
        self.assertEqual(stress(Pointer(),32)["correct"],32)
if __name__=="__main__":unittest.main()
