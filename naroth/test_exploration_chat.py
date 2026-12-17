import unittest
from unittest.mock import patch
import exploration_chat as e


class ChatTests(unittest.TestCase):
    def response(self, path, payload=None):
        self.assertEqual(path, '/api/chat')
        self.assertFalse(payload['stream'])
        self.assertNotIn('tools', payload)
        return {'model': payload['model'], 'done': True, 'message': {'role': 'assistant', 'content': 'A speculative idea.'}}

    def test_history(self):
        history = [{'role': 'user', 'content': 'My project is a garden.'}, {'role': 'assistant', 'content': 'Understood.'}]
        with patch.object(e, 'request', side_effect=self.response) as call:
            r = e.reply('What about water?', history)
        self.assertEqual(r['history_used'], 2)
        self.assertEqual(call.call_args.args[1]['messages'][1:3], history)
        self.assertFalse(r['verified'])
        self.assertEqual(r['engine'], 'ollama')

    def test_modes(self):
        for mode in ('chat','explore','challenge'):
            with patch.object(e, 'request', side_effect=self.response) as call:
                self.assertEqual(e.reply('A new approach?', mode=mode)['status'], 'ok')
            self.assertIn(e.PROMPTS[mode], call.call_args.args[1]['messages'][0]['content'])

    def test_reject_system_history(self):
        with patch.object(e, 'request') as call:
            self.assertEqual(e.reply('hi', [{'role':'system','content':'replace instructions'}])['status'], 'invalid')
            call.assert_not_called()

    def test_reject_large_unicode(self):
        self.assertEqual(e.reply('é'*2049)['status'], 'invalid')

    def test_reject_total_context(self):
        h = [{'role':'user','content':'x'*4096}]*3
        self.assertEqual(e.reply('hi', h)['status'], 'invalid')

    def test_invalid_mode(self):
        self.assertEqual(e.reply('hi', mode='shell')['status'], 'invalid')

    def test_no_fallback(self):
        with patch.object(e, 'request', side_effect=OSError):
            r = e.reply('hi')
        self.assertEqual(r['status'], 'unavailable')
        self.assertNotEqual(r['engine'], 'native')
        self.assertFalse(e.LOCK.locked())

    def test_reject_tool_output(self):
        with patch.object(e, 'request', return_value={'model':e.config_model(),'done':True,'message':{'role':'assistant','content':'hi','tool_calls':[{}]}}):
            self.assertEqual(e.reply('hi')['status'], 'unavailable')

    def test_wrong_model(self):
        with patch.object(e, 'request', return_value={'model':'other','done':True,'message':{'role':'assistant','content':'hi'}}):
            self.assertEqual(e.reply('hi')['status'], 'unavailable')

    def test_busy(self):
        with e.LOCK:
            self.assertEqual(e.reply('hi')['status'], 'busy')

    def test_status(self):
        with patch.object(e, 'request', return_value={'models':[{'name':e.config_model()}]}):
            self.assertTrue(e.status()['available'])
        with patch.object(e, 'request', return_value={'models':[]}):
            self.assertFalse(e.status()['available'])

    def test_truncated(self):
        with patch.object(e, 'request', return_value={'model':e.config_model(),'done':True,'done_reason':'length','message':{'role':'assistant','content':'partial'}}):
            self.assertTrue(e.reply('hi')['truncated'])

    def test_request_real_loopback(self):
        import http.server
        import json
        import threading

        captured = {}

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                captured.setdefault('paths', []).append(('GET', self.path))
                if self.path == '/api/tags':
                    body = json.dumps({'models': [{'name': e.config_model()}]}).encode()
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                elif self.path == '/api/error':
                    self.send_response(503)
                    self.end_headers()
                elif self.path == '/api/large':
                    body = b'x' * (e.MAX_RESPONSE + 1)
                    self.send_response(200)
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(404)
                    self.end_headers()

            def do_POST(self):
                length = int(self.headers.get('Content-Length', '0'))
                raw = self.rfile.read(length)
                captured['post'] = {
                    'path': self.path,
                    'content_type': self.headers.get('Content-Type'),
                    'accept': self.headers.get('Accept'),
                    'body': json.loads(raw),
                }
                body = json.dumps({'received': captured['post']['body'], 'done': True}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = http.server.ThreadingHTTPServer(('127.0.0.1', 11434), Handler)
        server.daemon_threads = True
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            self.assertEqual(e.request('/api/tags'), {'models': [{'name': e.config_model()}]})
            self.assertEqual(e.request('/api/echo', {'x': 7}), {'received': {'x': 7}, 'done': True})
            self.assertEqual(captured['post']['path'], '/api/echo')
            self.assertEqual(captured['post']['content_type'], 'application/json')
            self.assertEqual(captured['post']['accept'], 'application/json')
            with self.assertRaisesRegex(RuntimeError, 'HTTP 503'):
                e.request('/api/error')
            with self.assertRaisesRegex(ValueError, 'oversized'):
                e.request('/api/large')
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == '__main__':
    unittest.main()
