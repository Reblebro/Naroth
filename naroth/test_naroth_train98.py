import random,unittest
import torch
import native,cognition_train97 as prev,naroth_train98 as n
class PermutationTests(unittest.TestCase):
    def test_preserves_answers(self):
        for row in prev.items(96,123):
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
    def test_dev_counts_paired_consistency(self):
        rows=prev.items(24,98116,True)
        torch.manual_seed(5)
        model=native.Seth(context=64,dim=16,heads=2,layers=1)
        result=n.dev(model,rows,64)
        self.assertEqual(result['total'],24)
        self.assertEqual(len(result['domains']),6)
        self.assertEqual(sum(result['domains']),result['correct_both'])
        self.assertTrue(0<=result['consistent']<=24)
if __name__=="__main__":unittest.main()
