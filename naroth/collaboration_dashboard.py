"""Local-only read-only dashboard for an explicitly selected snapshot of evidence."""
import argparse
import html
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import crash_frames
import project_structure

MAX_REPORT=8*1024*1024


def bundle(log=None,previous=None,sources=()):
    if previous is not None and log is None: raise ValueError('--previous requires --log')
    if log is None and not sources: raise ValueError('select --log and/or --source')
    out=dict(format='seth-collaboration-snapshot-v1',release='0.49',scope='Explicit local snapshot; no source execution or edits. No direct ChatGPT connection. Review before manually sharing.')
    if log is not None: out['diagnostics']=crash_frames.report(log,previous)
    if sources: out['programming']=project_structure.report(sources)
    return out


def payload(data):
    raw=(json.dumps(data,indent=2,ensure_ascii=True)+'\n').encode()
    if len(raw)>MAX_REPORT: raise ValueError('report exceeds 8 MiB; select fewer files or smaller excerpts')
    return raw


def page(data,raw):
    facts=[]
    if 'diagnostics' in data:
        d=data['diagnostics']['current']; facts.extend([('Log lines',d['lines']),('Matched event lines',d['matched_lines']),('Native frame lines',d['native_frames']['parsed_native_frames'])])
        if 'coverage' in d:
            facts.append(('Log recognition',d['coverage']['status'].replace('_',' ')))
        if 'berberis_low_address_faults' in d:
            facts.append(('Reported low-address faults',d['berberis_low_address_faults']['count']))
        if 'frame_changes' in data['diagnostics']:
            facts.append(('Changed frame signatures',sum(r['status']!='unchanged' for r in data['diagnostics']['frame_changes'])))
            facts.append(('Changed contiguous frame runs',sum(r['status']!='unchanged' for r in data['diagnostics']['run_changes'])))
    if 'programming' in data:
        p=data['programming']['totals']; facts.extend([('Parsed source files',f"{p['parsed']}/{p['files']}"),('Definitions',p['definitions']),('Syntactic call sites',p['call_sites'])])
    cards=''.join(f'<div class="metric"><b>{html.escape(str(v))}</b><span>{html.escape(k)}</span></div>' for k,v in facts)
    return ('''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Seth | Collaboration</title>
<style>body{background:#11141c;color:#edf0f7;font:16px system-ui;margin:0}main{max-width:960px;margin:36px auto;padding:0 20px}h1{font-size:32px;margin-bottom:6px}p{color:#bfc6d6;line-height:1.5}.label{color:#b7a3ff;text-transform:uppercase;letter-spacing:2px;font-size:12px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:12px;margin:24px 0}.metric{background:#202532;padding:18px;border-radius:10px;display:flex;flex-direction:column;gap:5px}.metric b{font-size:28px}.metric span{color:#bdc5d5;font-size:13px}a{color:#b7a3ff}textarea{box-sizing:border-box;width:100%;height:420px;background:#181c26;color:#e9edf5;border:1px solid #394153;border-radius:8px;padding:12px;font:13px monospace}footer{margin-top:20px;color:#a6aec0;font-size:13px}</style>
<main><div class="label">Seth Native / v0.49 / local snapshot</div><h1>Development collaboration</h1><p>Evidence from files you explicitly selected. Review it before sharing. This dashboard is read-only and is not connected to ChatGPT.</p><div class="grid">'''+cards+'''</div><p><a href="/report.json" download="Seth-collaboration.json">Save consolidated JSON report</a></p><label for="report">Report preview (select and copy)</label><textarea id="report" readonly spellcheck="false">'''+html.escape(raw.decode())+'''</textarea><footer>No commands, uploads, external assets, or automatic transmission. Restart the command to refresh the snapshot.</footer></main></html>''').encode()


def server(data,port=8765):
    raw=payload(data); document=page(data,raw)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_GET(self):
            valid={f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}
            if self.headers.get('Host') not in valid:
                self.send_error(403); return
            route = self.path.partition('?')[0]
            if route not in ('/','/report.json'):
                self.send_error(404); return
            body,kind=(document,'text/html; charset=utf-8') if route=='/' else (raw,'application/json; charset=utf-8')
            self.send_response(200)
            self.send_header('Content-Type',kind); self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.send_header('Referrer-Policy','no-referrer')
            if route=='/report.json': self.send_header('Content-Disposition','attachment; filename="Seth-collaboration.json"')
            self.end_headers(); self.wfile.write(body)
    class LocalServer(HTTPServer):
        def get_request(self):
            conn,addr=super().get_request(); conn.settimeout(3); return conn,addr
    return LocalServer(('127.0.0.1',port),Handler)


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--log',type=Path); p.add_argument('--previous',type=Path); p.add_argument('--source',nargs='+',type=Path,default=[]); p.add_argument('--port',type=int,default=8765); p.add_argument('--json',action='store_true'); a=p.parse_args()
    try:
        data=bundle(a.log,a.previous,a.source)
        if a.json: print(payload(data).decode(),end=''); return 0
        if not 1024<=a.port<=65535: raise ValueError('port must be between 1024 and 65535')
        with server(data,a.port) as s:
            print(f'Open http://127.0.0.1:{s.server_port}/ in your browser. Ctrl+C stops the local dashboard.',flush=True)
            s.serve_forever()
    except KeyboardInterrupt: return 0
    except (ValueError,OSError) as e: print(f'Input error: {e}'); return 2

if __name__=='__main__': raise SystemExit(main())
