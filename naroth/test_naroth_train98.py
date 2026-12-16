import random,unittest
import torch
import native,cognition_train97 as prev,naroth_train98 as n
class PermutationTests(unittest.TestCase):
    def test_preserves_answers(self):
        rows=list(prev.items(96,123))
        self.assertEqual(len(rows),96)
        for row in rows:
            changed,back=n.permute(row,random.Random(17))
            self.assertEqual(changed[1],back[row[1]])
            self.assertEqual(sorted(back),list(range(4)))
            self.assertEqual(changed[2],row[2])
    def test_actual_gradient(self):
        torch.set_num_threads(1);torch.manual_seed(1)
        m=native.Seth(context=192,dim=24,heads=4,layers=1)
        loss=n.paired_loss(m,prev.items(6,991),random.Random(8),192)
        loss.backward()
        self.assertTrue(torch.isfinite(loss))
        self.assertTrue(any(p.grad is not None and p.grad.abs().sum()>0 for p in m.parameters()))
if __name__=="__main__":unittest.main()
