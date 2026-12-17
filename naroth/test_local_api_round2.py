"""Real loopback and local Git tests kept outside fixed-count bundles."""
import shutil
import tempfile
import unittest
from pathlib import Path

import exploration_chat as e
import self_develop96 as d
import selfdev_import97 as i


class ExplorationRequestTests(unittest.TestCase):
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


class ImportChainTests(unittest.TestCase):
    def test_chain_replays_real_mutation_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / 'chain-repo'
            repo.mkdir()
            shutil.copyfile(Path(__file__).resolve().parent / 'project_logs.py',
                            repo / 'project_logs.py')
            d.git(repo, 'init')
            d.git(repo, 'add', 'project_logs.py')
            d.git(repo, '-c', 'user.name=Test', '-c', 'user.email=test@invalid',
                  'commit', '-m', 'base')
            base = d.oid(repo)
            target = i.p.BY_ID['python-traceback']
            before = (repo / 'project_logs.py').read_text()
            strategy, after = next(i.e.mutations(before, target))
            self.assertNotEqual(after, before)
            self.assertIsInstance(strategy, str)
            (repo / 'project_logs.py').write_text(after)
            d.git(repo, 'add', 'project_logs.py')
            d.git(repo, '-c', 'user.name=Test', '-c', 'user.email=test@invalid',
                  'commit', '-m', 'mutation')
            commit = d.oid(repo)
            tree = d.git(repo, 'rev-parse', 'HEAD^{tree}')
            packet = dict(original_commit=base, experimental_commit=commit,
                          chain=[dict(target=target.id, base=base, commit=commit,
                                      tree=tree, backend='mutation')])
            i.chain(repo, packet)
            self.assertEqual(d.oid(repo), commit)


if __name__ == '__main__':
    unittest.main()
