"""Local, read-only evidence extraction from explicitly selected text logs."""
import argparse
from collections import deque, Counter
import hashlib
import json
import os
from pathlib import Path
import re
import stat

FORMAT = 'seth-project-logs-v1'
MAX_BYTES = 32 * 1024 * 1024
MAX_LINE = 16384
MAX_LINES = 500000
MAX_GROUPS = 256
CONTEXT_BEFORE = 2
CONTEXT_AFTER = 5
SAMPLE_CHARS = 1000
MAX_FRAME_SAMPLES = 32
# Preserve tags, process names, signal numbers/codes, exception types and source locations.
LOGCAT = re.compile(r'^\s*(?:\d{4}-)?\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}(?:\.\d+)?\s+(\d+)\s+(\d+)\s+([VDIWEAF])\s+([^:]{1,100}):\s*(.*)$')
BRIEF = re.compile(r'^\s*([VDIWEAF])/([^(:]{1,100})\(\s*\d+\s*\):\s*(.*)$')
STAMP = re.compile(r'^\s*(?:\[)?(?:\d{4}-\d{2}-\d{2}[ T])?\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z)?(?:\])?\s*')
SIGNAL = re.compile(r'\b(?:fatal signal\s+\d+|SIG(?:SEGV|ABRT|BUS|ILL|FPE)\b|segmentation fault\b)', re.I)
PANIC = re.compile(r"\b(?:panicked at\b|panic(?:ked)?[:!](?!\w)|fatal error\b|abort message:|aborted \(core dumped\))", re.I)
EXCEPTION = re.compile(r'\b(?:[A-Za-z_][\w.]*(?:Exception|Error)|(?:unhandled|uncaught) exception)\b|\bTraceback \(most recent call last\)(?!\w)', re.I)
ERROR = re.compile(r'^\s*(?:\[error\]|error(?:\[[^\]]+\])?:|E/)', re.I)
WARNING = re.compile(r'^\s*(?:\[warn(?:ing)?\]|warn(?:ing)?:|W/)', re.I)
FRAME = re.compile(r'^\s*(?:#\d+\s+(?:pc\s+)?(?:0x)?[\da-fA-F]{4,}\b|at\s+\S+\(|File "[^"\n]+", line \d+)')


# PenguDroid wrappers observed in Anubis V28 retest logs. A trace of a
# method invocation is not itself evidence of a missing implementation.
PENGU_LOG = re.compile(r'^\s*\[pengudroid:log\]\s+(TRACE|DEBUG|INFO|WARN(?:ING)?|ERROR|FATAL)\s+([^:]{1,100}):\s*(.*)$')
PENGU_VM_LOG = re.compile(r'^\s*\[pengu-vm:log/([vdiweaf])\]\s+([^:]{1,100}):\s*(.*)$')
PENGU_VM = re.compile(r'^\s*\[pengu-vm\]\s+(.*)$')
PENGU_JNI = re.compile(r'^\s*\[pengu-jni\]\s+(.*)$')
PENGU_LIBRARY = re.compile(r'^\s*\[find-library\]\s+(.*)$')
PENGU_LEVELS = {'TRACE':'V','DEBUG':'D','INFO':'I','WARN':'W','WARNING':'W','ERROR':'E','FATAL':'F'}
LOWADDR = re.compile(r'^LowAddr fault:\s+sig=(\d+)\s+si_addr=(0x[0-9a-fA-F]+)\s+si_code=(-?\d+)\s+guest_pc=(0x[0-9a-fA-F]+)(?:\s|$)')

def split_line(line):
    m = PENGU_LOG.match(line)
    if m:
        return PENGU_LEVELS[m[1]], m[2].strip(), m[3].strip()
    m = PENGU_VM_LOG.match(line)
    if m:
        return m[1].upper(), m[2].strip(), m[3].strip()
    m = PENGU_VM.match(line)
    if m:
        return '', 'pengu-vm', m[1].strip()
    m = PENGU_JNI.match(line)
    if m:
        return '', 'pengu-jni', m[1].strip()
    m = PENGU_LIBRARY.match(line)
    if m:
        return '', 'find-library', m[1].strip()
    m = LOGCAT.match(line)
    if m:
        return m[3], m[4].strip(), m[5].strip()
    m = BRIEF.match(line)
    if m:
        return m[1], m[2].strip(), m[3].strip()
    return '', '', STAMP.sub('', line, count=1).strip()


def classify(level, body, tag=""):
    if FRAME.match(body):
        return None
    if tag == 'berberis' and level in ('E','F') and LOWADDR.match(body):
        return 'signal'
    if tag == 'pengu-jni' and body.startswith('uncaught Dalvik exception in '):
        return 'exception'
    if tag == 'pengu-vm' and body.startswith('UNIMPLEMENTED method '):
        return 'unimplemented'
    if (tag == 'pengu-vm' and body.startswith('ClassLoader.loadClass missing ')) or (tag == 'find-library' and body.startswith('Missing: ')):
        return 'missing_dependency'
    if not tag and body.startswith('Media NDK is UNAVAILABLE:'):
        return 'unavailable'
    if SIGNAL.search(body):
        return 'signal'
    if PANIC.search(body):
        return 'panic_or_abort'
    if EXCEPTION.search(body):
        return 'exception'
    if level == 'F' or level == 'A':
        return 'fatal'
    if level == 'E' or ERROR.match(body):
        return 'error'
    if level == 'W' or WARNING.match(body):
        return 'warning'
    return None


def signature(kind, tag, body):
    # Replace only explicitly labelled volatile fields, not all hex or numeric values.
    normalized = re.sub(r'\b(pid|tid)\s*[:=]?\s*\d+\b', r'\1 <id>', body, flags=re.I)
    normalized = re.sub(r'\b(fault addr(?:ess)?|fault_address|pc|sp)\s*[:=]?\s*0x[0-9a-f]+\b', r'\1 <address>', normalized, flags=re.I)
    normalized = re.sub(r'\s+', ' ', normalized).strip()
    raw = json.dumps([kind, tag, normalized], ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(raw.encode()).hexdigest(), normalized[:SAMPLE_CHARS]


def excerpt(number, text):
    return {'line': number, 'text': text[:SAMPLE_CHARS], 'truncated': len(text) > SAMPLE_CHARS}


def read_log(path, *, observe=None):
    """Bounded streaming read, with provenance for the first occurrence of each signature."""
    digest = hashlib.sha256()
    groups = {}
    previous = deque(maxlen=CONTEXT_BEFORE)
    pending = []
    frame_samples = []
    bytes_read = frames = replacements = 0
    count = 0
    level_counts = Counter()
    fault_samples = []
    total_faults = 0
    # Reject devices, FIFOs, symlinks, and directories before opening; O_NONBLOCK
    # also avoids blocking if the selected path changes to a FIFO during open.
    path = Path(path).expanduser()
    mode = os.lstat(path).st_mode
    if stat.S_ISLNK(mode):
        raise OSError('symbolic links are not accepted')
    if not stat.S_ISREG(mode):
        raise ValueError('only regular text files are accepted')
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    start = os.fstat(fd)
    if not stat.S_ISREG(start.st_mode):
        os.close(fd)
        raise ValueError('only regular text files are accepted')
    with os.fdopen(fd, 'rb') as stream:
        if start.st_size > MAX_BYTES:
            raise ValueError('log exceeds 32 MiB limit; select a smaller excerpt')
        while True:
            raw = stream.readline(MAX_LINE + 1)
            if not raw:
                break
            count += 1
            bytes_read += len(raw)
            if len(raw) > MAX_LINE or count > MAX_LINES or bytes_read > MAX_BYTES:
                raise ValueError('log exceeds line, byte, or line-count limit')
            if b'\x00' in raw:
                raise ValueError('binary or UTF-16 input; select a UTF-8 text log')
            digest.update(raw)
            line = raw.decode('utf-8', errors='replace').rstrip('\r\n')
            replacements += line.count('\ufffd')
            item = excerpt(count, line)
            for group in pending:
                group['after'].append(item)
            pending = [g for g in pending if len(g['after']) < CONTEXT_AFTER]
            level, tag, body = split_line(line)
            if FRAME.match(body):
                frames += 1
                if len(frame_samples) < MAX_FRAME_SAMPLES:
                    frame_samples.append(item)
            if level:
                level_counts[level] += 1
            kind = classify(level, body, tag)
            if kind == 'signal' and tag == 'berberis' and (fault := LOWADDR.match(body)):
                total_faults += 1
                if len(fault_samples) < MAX_FRAME_SAMPLES:
                    fault_samples.append(dict(line=count, signal=int(fault[1]), fault_address=fault[2], signal_code=int(fault[3]), guest_pc=fault[4]))
            if observe is not None:
                observe(count, line, body, kind)
            if kind:
                key, normalized = signature(kind, tag, body)
                if key not in groups:
                    if len(groups) >= MAX_GROUPS:
                        raise ValueError('more than 256 distinct event groups; select a smaller excerpt')
                    group = dict(id=key, kind=kind, tag=tag, signature=normalized,
                                 count=0, first_line=count, last_line=count,
                                 sample=item, before=list(previous), after=[])
                    groups[key] = group
                    pending.append(group)
                group = groups[key]
                group['count'] += 1
                group['last_line'] = count
            previous.append(item)
        end = os.fstat(stream.fileno())
        if (start.st_size, start.st_mtime_ns, start.st_ctime_ns) != (end.st_size, end.st_mtime_ns, end.st_ctime_ns) or bytes_read != end.st_size:
            raise ValueError('log changed during reading; use a completed log file')
    priority = {'signal':0, 'panic_or_abort':1, 'fatal':2, 'exception':3, 'error':4, 'warning':5, 'unimplemented':6, 'missing_dependency':7, 'unavailable':8}
    ordered = sorted(groups.values(), key=lambda g: (priority[g['kind']], -g['count'], g['first_line']))
    return dict(sha256=digest.hexdigest(), bytes=bytes_read, lines=count,
                replacement_characters=replacements, stack_frame_lines=frames,
                stack_frame_samples=frame_samples, omitted_stack_frame_lines=frames-len(frame_samples),
                matched_lines=sum(g['count'] for g in ordered), unique_groups=len(ordered), groups=ordered,
                coverage=dict(status='events_detected' if ordered else 'no_recognized_events',
                              recognized_level_lines=sum(level_counts.values()), levels=dict(sorted(level_counts.items())),
                              scope='Pattern matching only; zero recognized events does not establish success.'),
                berberis_low_address_faults=dict(count=total_faults, samples=fault_samples, omitted=total_faults-len(fault_samples),
                                                scope='Reported guest addresses, not relative module offsets or root cause.'))


def compare(previous, current):
    old = {g['id']: g for g in previous['groups']}
    new = {g['id']: g for g in current['groups']}
    rows = []
    for key in sorted(old.keys() | new.keys()):
        a, b = old.get(key), new.get(key)
        x, y = (a['count'] if a else 0), (b['count'] if b else 0)
        g = b or a
        rows.append(dict(id=key, kind=g['kind'], tag=g['tag'], signature=g['signature'],
                         before=x, after=y, delta=y-x,
                         status='new_in_log' if not a else 'absent_in_log' if not b else 'increased' if y>x else 'decreased' if y<x else 'unchanged'))
    return dict(previous_sha256=previous['sha256'], current_sha256=current['sha256'],
                counts=dict(previous=previous['matched_lines'], current=current['matched_lines']),
                changes=rows)


def report(current, previous=None):
    now = read_log(current)
    out = dict(format=FORMAT, release='0.49', scope='Heuristic text matching, not root-cause diagnosis or proof of a regression. Only selected completed logs are read. Counts depend on logging duration and configuration. Samples and context can contain private data; inspect before sharing. No code execution, edits, network requests or automatic upload.', current=now)
    if previous is not None:
        old = read_log(previous)
        out['previous'] = old
        out['comparison'] = compare(old, now)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('log', type=Path)
    p.add_argument('--previous', type=Path)
    args = p.parse_args()
    try:
        out = report(args.log, args.previous)
    except (OSError, ValueError) as exc:
        print(json.dumps(dict(format=FORMAT, status='input_error', error=str(exc))))
        return 2
    print(json.dumps(out, ensure_ascii=True, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
