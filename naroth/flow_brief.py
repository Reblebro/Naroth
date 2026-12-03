"""Read-only compact evidence for human-mediated discussion of small teaching examples.
No execution, network requests, file changes, or automatic transmission.
"""
import argparse
import json
from pathlib import Path
import function_flow

LIMITATIONS = ('Static syntactic provenance only. Both branches examined. '
               'Not a correctness proof, runtime trace, or semantic influence analysis. '
               'No code executed. Source is included verbatim for human review before sharing.')

def brief(source, entry):
    r = function_flow.analyze(source, entry)
    relevant = set(r['return_nodes'])
    # Preserve the original node identity and line, so the recipient can inspect the source.
    evidence = []
    for n in r['nodes']:
        if n['id'] not in relevant or n['kind'] == 'input':
            continue
        item = dict(id=n['id'], kind=n['kind'], owner=n['owner'], line=n['line'], inputs=n['inputs'])
        for key in ('name','value','condition','alternatives'):
            if key in n: item[key] = n[key]
        evidence.append(item)
    return dict(format='flow-brief-v1',scope=LIMITATIONS,entry=entry,sha256=r['sha256'],source=source,
                return_node=r['returned']['id'],value_inputs=r['value_inputs'],control_inputs=r['control_inputs'],
                return_inputs=r['return_inputs'],
                input_nodes=[dict(id=n['id'],name=n['name']) for n in r['nodes'] if n['kind']=='input'],
                evidence=evidence,
                calls=[dict(caller=c['caller'],callee=c['callee'],line=c['line'],arguments=c['arguments'],result=c['result'],result_in_return_graph=c['result'] in relevant) for c in r['calls']],
                omitted_nonreturn_nodes=sum(n['id'] not in relevant and n['kind']!='input' for n in r['nodes']),executed=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path);p.add_argument('entry');a=p.parse_args()
    with a.source.open('rb') as f: raw=f.read(8193)
    print(json.dumps(brief(raw.decode('utf-8'),a.entry),ensure_ascii=False,separators=(',',':')))
if __name__=='__main__':main()
