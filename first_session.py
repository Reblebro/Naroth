"""Local first-install diagnostic; fixed examples only. No networking or project writes."""
import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import torch
import native
import calculation_practice as practice
import flow_brief

ROOT = Path(__file__).resolve().parent
SOURCE = '''def price(base, discount, member):
    if member:
        result = base - discount
    else:
        result = base
    return result

def invoice(subtotal, discount, member, shipping):
    return price(subtotal, discount, member) + shipping
'''


def locations(root, state):
    return {'general': state/'development-v49'/'best.pt',
            'composition': state/'composition-v49'/'best.pt',
            'reading': root/'seed'/'reading.pt'}


def model_check(path):
    start = time.monotonic()
    result = {'present': False, 'loaded': False, 'forward_ok': False}
    try:
        if not path.is_file():
            return result
        result['present'] = True
        if path.stat().st_size > 64*1024*1024:
            result['error'] = 'checkpoint_too_large'
            return result
        result['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
        model, checkpoint = native.load(path)
        result['loaded'] = True
        result['parameters'] = sum(p.numel() for p in model.parameters())
        result['training_step'] = int(checkpoint['step'])
        model.eval()
        with torch.inference_mode():
            logits = model(torch.tensor([[native.BOS, ord('x')]]))
        result['forward_ok'] = bool(logits.shape == (1,2,native.VOCAB) and torch.isfinite(logits).all())
        # No unrestricted prompt, no generated code execution.
    except Exception as exc:
        result['error'] = type(exc).__name__
    finally:
        result['seconds'] = round(time.monotonic()-start, 6)
    return result


def collect(root=ROOT, state=native.HOME):
    # This command runs as a dedicated process; leave CPU headroom.
    affinity = len(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity') else (os.cpu_count() or 1)
    threads = max(1, min(2, affinity))
    torch.set_num_threads(threads)
    start = time.monotonic()
    models = {name: model_check(path) for name,path in locations(root,state).items()}
    repairs = []
    for task in practice.TASKS:
        t = time.monotonic()
        try:
            row = practice.run(task,regroup=True)
            report = row['report']; counts = row['oracle_counts']
            passed = report['status']=='domain_matched' and counts['after']==counts['total']
            repairs.append(dict(name=task.name, passed=passed, counts=counts,
                                diff=report['proposal'].get('diff'), status=report['status'],
                                seconds=round(time.monotonic()-t,6)))
        except Exception as exc:
            repairs.append(dict(name=task.name, passed=False, error=type(exc).__name__))
    try:
        flow = flow_brief.brief(SOURCE,'invoice')
        flow_ok = flow['value_inputs']==['subtotal','discount','shipping'] and flow['control_inputs']==['member']
        comprehension = {'passed':flow_ok,'brief':flow}
    except Exception as exc:
        comprehension = {'passed':False,'error':type(exc).__name__}
    checks = dict(models_passed=sum(r['forward_ok'] for r in models.values()), models_total=len(models),
                  repairs_passed=sum(r['passed'] for r in repairs), repairs_total=len(repairs),
                  comprehension_passed=comprehension['passed'])
    ok = checks['models_passed']==checks['models_total'] and checks['repairs_passed']==checks['repairs_total'] and checks['comprehension_passed']
    return dict(format='seth-first-session-v1',release='0.49',status='pass' if ok else 'needs_review',
                scope='Fixed installation diagnostics, not a general intelligence or self-upgrade assessment. No personal-file scan, network requests, or automatic modifications. Inspect before sharing.',
                runtime=dict(python='.'.join(map(str,sys.version_info[:3])),torch=str(torch.__version__),threads=threads),
                models=models,repairs=repairs,comprehension=comprehension,checks=checks,
                seconds=round(time.monotonic()-start,6))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.parse_args()
    report=collect()
    print(json.dumps(report,indent=2,allow_nan=False))
    return 0 if report['status']=='pass' else 1

if __name__=='__main__':
    sys.exit(main())
