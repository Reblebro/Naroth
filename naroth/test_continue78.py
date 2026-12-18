import unittest,torch,native,parallel_train75
from continue78 import language_rows,key,rank,full,DEV,FRESH,HELD_OUT
class Continuation(unittest.TestCase):
 def test_holdout(self):
  blocked={key(p) for p,_ in DEV+FRESH+HELD_OUT}
  self.assertEqual(len(blocked),36)
  rows=language_rows(384)
  self.assertGreater(len(rows),100)
  self.assertFalse(blocked&{key(native.decode(r[1:s+1])) for r,s in rows})
  self.assertIn("Welcome Seth",{native.decode(r[1:s+1]) for r,s in rows})
 def test_rank_modes(self):
  base={'code':8,'syntax':8,'smoke':4,'trace':12,'chat':7}
  m={'code':8,'syntax':8,'smoke':4,'trace':10,'new_chat':6,'chat':7}
  self.assertEqual(rank(m,base,'language'),(True,True,6,10,7))
  self.assertEqual(rank(m,base,'balanced'),(True,10,6,7))
  self.assertEqual(rank(dict(m,code=7),base,'balanced'),(False,10,6,7))
  self.assertEqual(rank(dict(m,trace=6),base,'language'),(True,False,6,6,7))
 def test_full_adds_new_chat_accuracy(self):
  torch.set_num_threads(1);torch.manual_seed(5)
  m=native.Seth(context=192,dim=16,heads=2,layers=1)
  dev,_=parallel_train75.split()
  result=full(m,dev[:1],FRESH[:1])
  self.assertEqual(result['total'],1)
  self.assertEqual(sum(v['total'] for v in result['levels'].values()),1)
  self.assertEqual(len(result['examples']),1)
  self.assertIn(result['new_chat'],(0,1))
  for key in ('trace','code','syntax','chat','smoke'):
   self.assertIsInstance(result[key],int)
if __name__=="__main__":unittest.main()
