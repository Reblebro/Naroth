import unittest
import torch
from dialogue82 import UNKNOWN, normalized, Dialogue
from dialogue84 import groups, words, WordView, choose, score, accept, passes, word_model, rows_for

class Dialogue84Tests(unittest.TestCase):
    def test_split_isolation(self):
        train,dev,old,history,fresh,blind=groups()
        self.assertEqual(len(blind),60)
        self.assertEqual({i for _,i in blind},set(range(UNKNOWN+1)))
        seen=set()
        for group in (train,dev,old,history,fresh,blind):
            keys={normalized(p) for p,_ in group}
            self.assertEqual(len(keys),len(group))
            self.assertFalse(keys & seen)
            seen.update(keys)
        self.assertGreater(len(train),500)

    def test_word_view(self):
        v=WordView([("a luminous star",1),("stars emit light",1),("install software",UNKNOWN)])
        x=v.encode([("luminous stars",1),("zzzzzz",UNKNOWN)])
        self.assertTrue(torch.isfinite(x).all())
        self.assertAlmostEqual(float(x[0].norm()),1.,places=5)
        self.assertEqual(float(x[1].norm()),0.)
        self.assertTrue(words("luminous") & words("luminosity"))

    def test_disagreement_and_unknown(self):
        row=dict(predicted=2,word=2,expected=2,confidence=.99,margin=.9,word_conf=.99,word_margin=.9)
        c=(.35,.05,.25,.05)
        self.assertTrue(accept(row,c))
        self.assertFalse(accept(dict(row,word=UNKNOWN),c))
        self.assertFalse(accept(dict(row,predicted=UNKNOWN,word=UNKNOWN),c))

    def test_calibration_and_gate(self):
        ok=dict(predicted=2,word=2,expected=2,confidence=.99,margin=.9,word_conf=.99,word_margin=.9)
        bad=dict(ok,expected=UNKNOWN,word_conf=.3)
        rows=[ok,bad];c=choose(rows)
        self.assertEqual(score(rows,c)["wrong_answers"],0)
        self.assertEqual(score(rows,c)["correct_answers"],1)
        results={k:dict(correct_answers=30,wrong_answers=0,unknown=5,unknown_rejected=5) for k in ("old","history","fresh","blind")}
        self.assertTrue(passes(results))
        results["blind"]["wrong_answers"]=1
        self.assertFalse(passes(results))

    def test_word_model_and_rows_for_small_rows(self):
        torch.set_num_threads(1);torch.manual_seed(84)
        train=[("hello seth",0),("goodbye now",1),("unrelated item",UNKNOWN)]
        view=WordView(train)
        word=word_model(len(view.vocab))
        char=Dialogue()
        rows=rows_for(char,word,view,train)
        self.assertEqual(len(rows),len(train))
        for (prompt,label),row in zip(train,rows):
            self.assertEqual(row["prompt"],prompt)
            self.assertEqual(row["expected"],label)
            self.assertIn(row["predicted"],range(UNKNOWN+1))
            self.assertIn(row["word"],range(UNKNOWN+1))
            self.assertTrue(0<=row["word_conf"]<=1)
            self.assertGreaterEqual(row["word_margin"],0)
            self.assertIn("confidence",row)
            self.assertIn("margin",row)
if __name__=="__main__":unittest.main()
