import unittest
from unittest.mock import patch
import native_chat_adapter as a

class Chat65Tests(unittest.TestCase):
    def test_symbolic_without_weights(self):
        with patch.object(a,'workshop',return_value=None):
            r=a.reply('write a function calculate(values) that sum squares of even values in values using loop')
        self.assertEqual(r['status'],'suggestion')
        self.assertEqual(r['method'],'symbolic65')
        self.assertFalse(r['neural']); self.assertFalse(r['verified'])
        self.assertIn('def calculate(values):',r['answer'])
    def test_wrong_argument(self):
        self.assertIsNone(a.symbolic_for('write a function f(a) that sum even values in b'))
    def test_plain(self):
        self.assertEqual(a.reply('count odd values in numbers')['program'],['filter:odd','count'])
    def test_neural_route_preserved(self):
        with patch.object(a,'workshop',return_value=None):
            self.assertEqual(a.reply('write a function f(x,y) that add x and y')['status'],'unavailable')

if __name__=='__main__': unittest.main()
