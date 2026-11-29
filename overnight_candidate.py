"""Explicitly started, bounded local training experiment; never installs weights."""
import argparse, hashlib, json, random, tempfile, time
from pathlib import Path
import torch
import native, intelligence, balanced, focus
from report_bridge import publish

ROOT = Path(__file__).resolve().parent

def run(steps, cases, destination):
    torch.set_num_threads(2)
    torch.manual_seed(51023)
    rng = random.Random(51023)
    base = ROOT / 'seed' / 'composition-best.pt'
    parent = Path.home() / '.local/state/seth-experiments'
    parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    out = Path(tempfile.mkdtemp(prefix='candidate-', dir=parent))
    start = time.monotonic()
    report = {'format': 'seth-candidate-v1', 'project': 'overnight',
              'run': out.name, 'status': 'starting', 'requested_steps': steps,
              'completed_steps': 0,
              'scope': 'Synthetic expression transfer only; no automatic installation.'}

    def emit():
        report['elapsed_seconds'] = round(time.monotonic() - start, 1)
        publish(destination, 'overnight', (json.dumps(report, sort_keys=True, indent=2)+'\n').encode())

    emit()
    try:
        model, checkpoint = native.load(base)
        report['base_sha256'] = hashlib.sha256(base.read_bytes()).hexdigest()
        report['base_step'] = checkpoint['step']
        held = {'expression_transfer': intelligence.examples(cases, 915103, 'night_eval_')}
        def score():
            r = intelligence.evaluate_model(model, held)['expression_transfer']
            return {'correct': r['correct'], 'total': r['total']}
        report['before'] = score()
        report['status'] = 'training'
        emit()
        new = intelligence.encode(intelligence.examples(4800, 915102, 'night_train_'))
        replay = balanced.masked_records(ROOT / 'retrieval-train.jsonl')
        opt = torch.optim.AdamW(model.parameters(), lr=0.0001)
        for i in range(1, steps + 1):
            model.train()
            opt.zero_grad(set_to_none=True)
            pool = rng.sample(new, 8) + rng.sample(replay, 8)
            x, y = focus.batch(pool, rng, 16, model.config['context'])
            loss = balanced.selective_loss(model, x, y)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1)
            opt.step()
            if i % 100 == 0 or i == steps:
                native.save({'config': model.config, 'model': model.state_dict(),
                             'step': checkpoint['step'] + i, 'validation_loss': None,
                             'objective': 'overnight-expression-v1', 'lineage': report['base_sha256']},
                            out / 'candidate.pt')
                report['completed_steps'] = i
                emit()
        report['status'] = 'evaluating'
        emit()
        report['after'] = score()
        report['candidate_sha256'] = hashlib.sha256((out / 'candidate.pt').read_bytes()).hexdigest()
        report['status'] = 'complete_review_required'
        emit()
    except Exception as exc:
        report['status'] = 'failed'
        report['failure_type'] = type(exc).__name__
        emit()
        raise
    print(json.dumps(report, indent=2), flush=True)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--steps', type=int, default=1200)
    p.add_argument('--cases', type=int, default=128)
    p.add_argument('--destination', type=Path, required=True)
    a = p.parse_args()
    if not 1 <= a.steps <= 1200 or not 16 <= a.cases <= 128:
        p.error('steps 1-1200, cases 16-128')
    run(a.steps, a.cases, a.destination)

if __name__ == '__main__':
    main()
