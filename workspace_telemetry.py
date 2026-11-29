"""Nonblocking local status snapshots and evidence-based chat metrics."""
import copy
import math
import threading
import time


class StatusCache:
    """Single worker, last successful snapshot, explicit age and failure state.

    The collector must enforce timeouts on its own I/O. A slow or stuck
    collector never blocks readers or causes additional workers to pile up.
    """
    def __init__(self, collector, interval=15, stale_after=45, clock=time.monotonic):
        if not 0 < interval <= stale_after:
            raise ValueError('invalid cache timing')
        self.collector = collector
        self.interval = interval
        self.stale_after = stale_after
        self.clock = clock
        self.lock = threading.Lock()
        self.data = None
        self.observed = None
        self.next_attempt = 0
        self.working = False
        self.failed = False

    def refresh(self):
        with self.lock:
            if self.working or self.clock() < self.next_attempt:
                return False
            self.working = True
        try:
            threading.Thread(target=self._collect, daemon=True).start()
        except RuntimeError:
            with self.lock:
                self.working = False
                self.failed = True
                self.next_attempt = self.clock() + self.interval
            return False
        return True

    def _collect(self):
        try:
            data = self.collector()
            if type(data) is not dict:
                raise ValueError('collector must return a dict')
            data = copy.deepcopy(data)
            with self.lock:
                self.data = data
                self.observed = self.clock()
                self.failed = False
        except Exception:
            # No exception text or potentially private paths in browser telemetry.
            with self.lock:
                self.failed = True
        finally:
            with self.lock:
                self.working = False
                self.next_attempt = self.clock() + self.interval

    def snapshot(self):
        self.refresh()
        with self.lock:
            age = None if self.observed is None else max(0, self.clock() - self.observed)
            stale = age is None or age >= self.stale_after or self.failed
            return {'data': copy.deepcopy(self.data),
                    'age_seconds': None if age is None else round(age, 2),
                    'stale': stale, 'refreshing': self.working,
                    'state': ('unavailable' if self.failed and age is None else
                              'stale' if self.failed or (age is not None and stale) else
                              'checking' if age is None else 'current')}


def _number(value, maximum):
    return type(value) is int and 0 <= value <= maximum


def inference_metrics(engine, result=None, elapsed_seconds=None, context_capacity=None):
    """Use engine-provided counters only. Wall time is not neural utilization."""
    if engine not in ('native', 'ollama'):
        raise ValueError('unsupported engine')
    elapsed = None
    if type(elapsed_seconds) in (int, float) and 0 <= elapsed_seconds <= 86400 and math.isfinite(elapsed_seconds):
        elapsed = round(elapsed_seconds, 3)
    metrics = {'engine': engine, 'wall_seconds': elapsed, 'generated_tokens': None,
               'tokens_per_second': None, 'context_pct': None,
               'context_over_capacity': None, 'context_estimate': False}
    if engine != 'ollama' or type(result) is not dict or result.get('done') is not True:
        return metrics
    p, g, ns = (result.get(k) for k in ('prompt_eval_count', 'eval_count', 'eval_duration'))
    if _number(g, 10**7):
        metrics['generated_tokens'] = g
        if _number(ns, 86400 * 10**9) and ns >= 1000 and g:
            metrics['tokens_per_second'] = round(g * 10**9 / ns, 2)
        if _number(p, 10**7) and _number(context_capacity, 10**7) and context_capacity > 0:
            metrics['context_pct'] = round(100 * min(p + g, context_capacity) / context_capacity, 1)
            metrics['context_over_capacity'] = p + g > context_capacity
            metrics['context_estimate'] = True
    return metrics
