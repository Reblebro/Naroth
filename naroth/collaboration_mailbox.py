"""Read-only GitHub requests and atomic Dropbox receipts. No remote code execution."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import time

from project_review import assess

VERSION = '0.52'
ENDPOINT = 'repos/Reblebro/Naroth/contents/collaboration/inbox-v51.json?ref=main'
REPORTS = {'anubis', 'scale', 'scale-build'}
LIMIT = 65536
ID = re.compile(r'[a-z0-9][a-z0-9-]{0,63}', re.ASCII)


def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError('duplicate JSON key')
        result[k] = v
    return result


def parse(raw):
    if len(raw) > LIMIT:
        raise ValueError('input too large')
    return json.loads(raw, object_pairs_hook=unique)


def read_file(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise ValueError('not a regular file')
        raw = f.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError('file too large')
    return raw


def fetch(runner=None):
    run = subprocess.run if runner is None else runner
    result = run(['gh', 'api', '--hostname', 'github.com', '--method', 'GET', ENDPOINT],
                 cwd=Path.home(), capture_output=True, timeout=20, check=True)
    if len(result.stdout) > 2 * LIMIT:
        raise ValueError('GitHub response too large')
    envelope = json.loads(result.stdout, object_pairs_hook=unique)
    if envelope.get('encoding') != 'base64' or envelope.get('type') != 'file':
        raise ValueError('invalid GitHub file response')
    return base64.b64decode(''.join(envelope['content'].split()), validate=True)


def report_summary(data, project):
    """Return only allowlisted numerical evidence and a validated revision."""
    r = parse(data)
    if type(r) is not dict or r.get('project') != project:
        raise ValueError('report identity mismatch')
    expected = 'seth-build-report-v1' if project == 'scale-build' else 'seth-report-bridge-v1'
    if r.get('format') != expected:
        raise ValueError('unknown report format')
    out = {}
    repo = r.get('repository')
    if type(repo) is dict:
        head = repo.get('head')
        if type(head) is str and re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', head):
            out['head'] = head
    d = r.get('diagnostics')
    if type(d) is dict:
        for k in ('lines', 'bytes', 'matched_lines', 'recognized_lines', 'low_address_faults', 'native_frame_count', 'omitted_events'):
            n = d.get(k)
            if type(n) is int and 0 <= n <= 2**31-1:
                out[k] = n
        kinds = d.get('kinds')
        if type(kinds) is dict:
            out['kinds'] = {k: n for k, n in kinds.items()
                            if k in {'error', 'exception', 'missing_dependency', 'signal', 'unavailable', 'unimplemented', 'fatal error', 'warning', 'note', 'linker'}
                            and type(n) is int and 0 <= n <= 2**31-1}
    n = r.get('reported_exit_code')
    if type(n) is int and 0 <= n <= 255:
        out['reported_exit_code'] = n
    return out


def respond(raw, destination):
    inbox = parse(raw)
    if type(inbox) is not dict or set(inbox) != {'format', 'requests'} or inbox['format'] != 'seth-inbox-v1':
        raise ValueError('invalid inbox schema')
    requests = inbox['requests']
    if type(requests) is not list or not 1 <= len(requests) <= 16:
        raise ValueError('request count out of range')
    seen = set()
    for request in requests:
        if type(request) is not dict or type(request.get('id')) is not str or not ID.fullmatch(request['id']):
            raise ValueError('invalid request ID')
        if request['id'] in seen:
            raise ValueError('duplicate request ID')
        seen.add(request['id'])
        if request.get('action') == 'ping' and set(request) == {'id', 'action'}:
            continue
        if (request.get('action') in ('report_status', 'report_summary') and set(request) == {'id', 'action', 'report'}
                and type(request['report']) is str and request['report'] in REPORTS):
            continue
        if (request.get('action') == 'note' and set(request) == {'id', 'action', 'text'}
                and type(request['text']) is str and 1 <= len(request['text']) <= 1000):
            continue
        raise ValueError('unsupported request')
    scale_head = None
    try:
        scale_head = report_summary(read_file(destination / 'scale.json'), 'scale').get('head')
    except (OSError, ValueError, RecursionError):
        pass
    replies = []
    for request in requests:
        reply = {'id': request['id'], 'action': request['action'], 'status': 'ok'}
        if request['action'] == 'note':
            reply.update(status='received_not_interpreted', note=request['text'])
        if request['action'] in ('report_status', 'report_summary'):
            report = request['report']
            reply['report'] = report
            try:
                data = read_file(destination / (report + '.json'))
                reply.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
                if request['action'] == 'report_summary':
                    reply['summary'] = report_summary(data, report)
            except FileNotFoundError:
                reply['status'] = 'missing'
            except (OSError, ValueError):
                reply['status'] = 'unavailable'
        if request['action'] == 'report_summary':
            reply['assessment'] = assess(reply['report'], reply['status'], reply.get('summary'), scale_head)
        replies.append(reply)
    return {'format': 'seth-receipt-v1', 'mailbox_version': VERSION,
            'inbox_sha256': hashlib.sha256(raw).hexdigest(), 'replies': replies,
            'scope': 'Selected report summaries, rule-based assessments and inert notes; no model inference, code execution, or source changes.'}


def publish(destination, receipt, name='mailbox-receipt.json'):
    if name not in ('mailbox-receipt.json', 'mailbox-heartbeat.json'):
        raise ValueError('unsupported output name')
    path = destination / name
    raw = (json.dumps(receipt, sort_keys=True, indent=2) + '\n').encode()
    try:
        if read_file(path) == raw:
            return False
    except FileNotFoundError:
        pass
    fd, name = tempfile.mkstemp(prefix='.mailbox-', dir=destination)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)
    return True


def heartbeat(receipt, now=None):
    """A successful GitHub response observed in a five-minute UTC window."""
    t = int(time.time() if now is None else now)
    return {'format': 'seth-mailbox-heartbeat-v1',
            'mailbox_version': VERSION,
            'window_start_utc': t // 300 * 300,
            'window_seconds': 300,
            'inbox_sha256': receipt['inbox_sha256'],
            'scope': 'Successful local GitHub poll; not proof of model reasoning or Dropbox upload.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--destination', required=True, type=Path)
    p.add_argument('--inbox', type=Path, help='Local fixture instead of GitHub')
    args = p.parse_args()
    try:
        dest = args.destination.expanduser().resolve(strict=True)
        if not dest.is_dir():
            raise ValueError('destination is not a directory')
        raw = read_file(args.inbox) if args.inbox else fetch()
        receipt = respond(raw, dest)
        changed = publish(dest, receipt)
        if not args.inbox:
            publish(dest, heartbeat(receipt), 'mailbox-heartbeat.json')
        print('Mailbox receipt updated' if changed else 'Mailbox receipt unchanged')
    except (OSError, ValueError, TypeError, KeyError, RecursionError, subprocess.SubprocessError):
        p.exit(1, 'Mailbox poll failed; previous receipt retained.\n')


if __name__ == '__main__':
    main()
