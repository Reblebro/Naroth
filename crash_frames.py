"""Compare exact native stack-frame observations in selected completed text logs.
No execution, symbol resolution, crash attribution, or source modification.
"""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
import re
import project_logs as logs

FORMAT = 'seth-crash-frames-v1'
MAX_SIGNATURES = 1024
MAX_RUN_FRAMES = 128
MAX_RUNS = 1024
NATIVE = re.compile(r'^\s*#(\d{1,4})\s+pc\s+(?:0x)?([0-9a-fA-F]{4,16})\s+(\S+)(?:\s+(.*))?$')
BUILD = re.compile(r'\(BuildId:\s*([0-9a-fA-F]{8,128})\)')
MODULE = re.compile(r'^(?:/[^\s]+|\[[^\s]+\]|[^/\s]+\.so(?:\.\d+)*)$')


def frame(body):
    m = NATIVE.fullmatch(body)
    if not m or not MODULE.fullmatch(m[3]) or len(m[3]) > 1024:
        return None
    suffix = m[4] or ''
    builds = BUILD.findall(suffix)
    if (len(builds) > 1 or suffix.count('BuildId:') != len(builds)):
        return None
    return dict(index=int(m[1]), relative_pc=hex(int(m[2],16)), module=m[3],
                build_id=builds[0].lower() if builds else None)


def key(row):
    return hashlib.sha256(json.dumps([row['module'],row['relative_pc'],row['build_id']],
                                     separators=(',',':')).encode()).hexdigest()


class Collector:
    def __init__(self):
        self.rows = {}
        self.modules = Counter()
        self.total = 0
        self.unparsed = 0
        self.runs = {}
        self.active = []
        self.active_first = None
        self.active_last = None
        self.active_index = None
        self.active_start_index = None

    def finish_run(self):
        if not self.active:
            return
        seq = self.active
        identity = hashlib.sha256(json.dumps([self.active_start_index, seq], separators=(',', ':')).encode()).hexdigest()
        if identity not in self.runs:
            if len(self.runs) >= MAX_RUNS:
                raise ValueError('native frame run limit exceeded; select a smaller excerpt')
            self.runs[identity] = dict(id=identity, start_index=self.active_start_index,
                frame_ids=seq, count=0, first_line=self.active_first, last_line=self.active_last)
        self.runs[identity]['count'] += 1
        self.runs[identity]['last_line'] = self.active_last
        self.active = []

    def observe_run(self, parsed, identity, number):
        if self.active and (number != self.active_last + 1 or parsed['index'] != self.active_index + 1):
            self.finish_run()
        if not self.active:
            self.active_first = number
            self.active_start_index = parsed['index']
        if len(self.active) >= MAX_RUN_FRAMES:
            raise ValueError('native frame run too long; select a smaller excerpt')
        self.active.append(identity)
        self.active_index = parsed['index']
        self.active_last = number

    def observe(self, number, line, body, kind):
        if not logs.FRAME.match(body):
            self.finish_run()
            return
        parsed = frame(body)
        if parsed is None:
            self.finish_run()
            self.unparsed += 1
            return
        self.total += 1
        self.modules[parsed['module']] += 1
        identity = key(parsed)
        self.observe_run(parsed, identity, number)
        if identity not in self.rows:
            if len(self.rows) >= MAX_SIGNATURES:
                raise ValueError('native frame signature limit exceeded; select a smaller excerpt')
            self.rows[identity] = dict(id=identity, module=parsed['module'],
                relative_pc=parsed['relative_pc'], build_id=parsed['build_id'], count=0,
                top_frame_count=0, first_line=number, last_line=number,
                first_sample=logs.excerpt(number,line), last_sample=logs.excerpt(number,line))
        row = self.rows[identity]
        row['count'] += 1
        row['top_frame_count'] += parsed['index'] == 0
        row['last_line'] = number
        row['last_sample'] = logs.excerpt(number,line)

    def result(self):
        self.finish_run()
        return dict(contiguous_frame_runs=sorted(self.runs.values(),key=lambda r:r['id']),
                    total_frame_runs=sum(r['count'] for r in self.runs.values()),
                    parsed_native_frames=self.total, unparsed_frame_lines=self.unparsed,
                    unique_frame_signatures=len(self.rows),
                    modules=[dict(module=m,count=c) for m,c in sorted(self.modules.items())],
                    frames=sorted(self.rows.values(),key=lambda r:(-r['top_frame_count'],-r['count'],r['id'])))


def read(path):
    c = Collector()
    r = logs.read_log(path, observe=c.observe)
    r['native_frames'] = c.result()
    return r


def compare(old,new):
    a = {r['id']:r for r in old['native_frames']['frames']}
    b = {r['id']:r for r in new['native_frames']['frames']}
    rows = []
    for k in sorted(a.keys() | b.keys()):
        x,y = a.get(k),b.get(k)
        template = y or x
        before,after = (x['count'] if x else 0),(y['count'] if y else 0)
        rows.append(dict(id=k,module=template['module'],relative_pc=template['relative_pc'],
                         build_id=template['build_id'],before=before,after=after,delta=after-before,
                         status='new_in_log' if x is None else 'absent_in_log' if y is None else
                         'increased' if after>before else 'decreased' if after<before else 'unchanged',
                         previous_first_line=x['first_line'] if x else None,
                         current_first_line=y['first_line'] if y else None))
    return rows


def compare_runs(old,new):
    a = {r['id']:r for r in old['native_frames']['contiguous_frame_runs']}
    b = {r['id']:r for r in new['native_frames']['contiguous_frame_runs']}
    result = []
    for k in sorted(a.keys() | b.keys()):
        x,y = a.get(k),b.get(k)
        r = y or x
        before,after = (x['count'] if x else 0),(y['count'] if y else 0)
        result.append(dict(id=k,start_index=r['start_index'],frame_ids=r['frame_ids'],before=before,after=after,
            status='new_in_log' if x is None else 'absent_in_log' if y is None else
            'increased' if after>before else 'decreased' if after<before else 'unchanged'))
    return result


def report(current,previous=None):
    now=read(current)
    out=dict(format=FORMAT,release='0.49',scope='Native relative-PC frame observations and contiguous sequential-index runs only, not unique crashes, complete traces, stack-to-crash attribution or root cause. Interleaved or separated frames may split or mix runs. Exact module path, offset and optional build ID define identity; path changes or rebuilds may change identity. Missing build IDs do not prove equal binaries. Counts depend on log duration and configuration. Inspect excerpts before sharing. No source execution, editing or network requests.',current=now)
    if previous is not None:
        old=read(previous)
        out.update(previous=old,comparison=logs.compare(old,now),frame_changes=compare(old,now),run_changes=compare_runs(old,now))
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('log',type=Path)
    p.add_argument('--previous',type=Path)
    args=p.parse_args()
    try:
        r=report(args.log,args.previous)
    except (OSError,ValueError) as e:
        print(json.dumps(dict(format=FORMAT,status='input_error',error=str(e))))
        return 2
    print(json.dumps(r,ensure_ascii=True,indent=2))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
