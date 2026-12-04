import unittest,native
from continue78 import language_rows,key,DEV,FRESH,HELD_OUT
class Continuation(unittest.TestCase):
 def test_holdout(self):
  blocked={key(p) for p,_ in DEV+FRESH+HELD_OUT}
  self.assertEqual(len(blocked),36)
  rows=language_rows(384)
  self.assertGreater(len(rows),100)
  self.assertFalse(blocked&{key(native.decode(r[1:s+1])) for r,s in rows})
if __name__=="__main__":unittest.main()
