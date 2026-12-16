import io
import json
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
import local_verification66 as v


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        bodies = {'/': b'<html><body>verification home</body></html>',
                  '/chat': b'<html><body><form id="chat-form"></form></body></html>'}
        body = bodies.get(self.path)
        if body is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class LocalVerificationTests(unittest.TestCase):
    def start_server(self):
        server = ThreadingHTTPServer(('127.0.0.1', 8766), Handler)
        thread = threading.Thread(target=server.serve_forever,
                                  kwargs={'poll_interval': 0.05}, daemon=True)
        thread.start()

        def stop():
            server.shutdown()
            server.server_close()
            thread.join(5)

        self.addCleanup(stop)
        return server

    def test_page_uses_real_loopback_http(self):
        self.start_server()
        ok = v.page('/', b'<html')
        self.assertEqual(ok['status'], 'pass')
        self.assertEqual(ok['http_status'], 200)
        self.assertIsInstance(ok['elapsed_ms'], int)
        self.assertGreaterEqual(ok['elapsed_ms'], 0)
        chat = v.page('/chat', b'id="chat-form"')
        self.assertEqual((chat['status'], chat['http_status']), ('pass', 200))
        missing = v.page('/missing', b'x')
        self.assertEqual((missing['status'], missing['http_status']), ('fail', 404))
        wrong = v.page('/', b'not on page')
        self.assertEqual((wrong['status'], wrong['http_status']), ('fail', 200))

    def test_brain_runs_fixed_local_bundle(self):
        result = v.brain()
        self.assertEqual(result['status'], 'pass')
        self.assertEqual(result['tests_run'], 30)
        self.assertIn('approved local test bundle', result['baseline'])
        self.assertGreaterEqual(result['elapsed_ms'], 0)

    def test_report_and_main_write_real_verification(self):
        self.start_server()
        report = v.report()
        self.assertEqual(report['format'], 'seth-verification-v1')
        self.assertIsInstance(report['checked_utc'], int)
        self.assertEqual(report['brain']['status'], 'pass')
        self.assertEqual((report['website_home']['status'], report['website_home']['http_status']), ('pass', 200))
        self.assertEqual((report['website_chat']['status'], report['website_chat']['http_status']), ('pass', 200))
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / 'state' / 'verification.json'
            out = io.StringIO()
            with patch.object(v, 'DEST', dest), redirect_stdout(out):
                rc = v.main()
            self.assertEqual(rc, 0)
            data = json.loads(dest.read_text())
            self.assertEqual(json.loads(out.getvalue()), data)
            self.assertEqual(data['format'], 'seth-verification-v1')
            self.assertEqual(data['brain']['status'], 'pass')
            self.assertEqual(data['website_home']['status'], 'pass')
            self.assertEqual(data['website_chat']['status'], 'pass')


if __name__ == '__main__':
    unittest.main()
