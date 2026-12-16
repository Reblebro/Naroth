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
    def test_workshop_subprocess_gets_minimal_environment(self):
        import json, os, subprocess, tempfile
        from pathlib import Path
        message = 'write a function f(x,y) that add x and y'
        prompt = a.prompt_for(message)
        output = prompt + '\n' + json.dumps({'completion': 'x + y'})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hostile = {'GH_TOKEN': 'secret', 'SETH_IOS_TOKEN': 'secret',
                       'AWS_SECRET_ACCESS_KEY': 'secret'}
            with patch.dict(os.environ, hostile), \
                 patch.object(a, 'workshop', return_value=root), \
                 patch.object(a.subprocess, 'run',
                              return_value=subprocess.CompletedProcess([], 0, stdout=output)) as run:
                response = a.reply(message)
            env = run.call_args.kwargs.get('env')
        self.assertEqual(response['status'], 'suggestion')
        self.assertIsNotNone(env)
        for key in hostile:
            self.assertNotIn(key, env)
        self.assertEqual(env.get('SETH_NATIVE_CHAT_DIR'), str(root))
        self.assertIn('PATH', env)

if __name__=='__main__': unittest.main()
