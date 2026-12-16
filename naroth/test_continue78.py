import unittest,native
from continue78 import language_rows,key,rank,DEV,FRESH,HELD_OUT
class Continuation(unittest.TestCase):
 def test_holdout(self):
  blocked={key(p) for p,_ in DEV+FRESH+HELD_OUT}
  self.assertEqual(len(blocked),36)
  rows=language_rows(384)
  self.assertGreater(len(rows),100)
  self.assertFalse(blocked&{key(native.decode(r[1:s+1])) for r,s in rows})
 def test_rank_modes(self):
  base={'code':8,'syntax':8,'smoke':4,'trace':12,'chat':7}
  m={'code':8,'syntax':8,'smoke':4,'trace':10,'new_chat':6,'chat':7}
  self.assertEqual(rank(m,base,'language'),(True,True,6,10,7))
  self.assertEqual(rank(m,base,'balanced'),(True,10,6,7))
  self.assertEqual(rank(dict(m,code=7),base,'balanced'),(False,10,6,7))
  self.assertEqual(rank(dict(m,trace=6),base,'language'),(True,False,6,6,7))
if __name__=="__main__":unittest.main()
