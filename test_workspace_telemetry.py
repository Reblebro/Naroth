import threading
import time
import unittest
from workspace_telemetry import StatusCache, inference_metrics


def wait_idle(cache):
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        with cache.lock:
            if not cache.working:
                return
        time.sleep(.005)
    raise AssertionError('worker did not finish')


class CacheTests(unittest.TestCase):
    def test_nonblocking_and_single_worker(self):
        started, release = threading.Event(), threading.Event()
        calls = []
        def collect():
            calls.append(1)
            started.set()
            release.wait(2)
            return {'runtime': 'ready'}
        c = StatusCache(collect)
        self.addCleanup(release.set)
        c.refresh()
        self.assertTrue(started.wait(1))
        for _ in range(20):
            self.assertTrue(c.snapshot()['refreshing'])
        self.assertEqual(len(calls), 1)
        release.set()
        wait_idle(c)
        self.assertEqual(c.snapshot()['data'], {'runtime': 'ready'})

    def test_failure_retains_last_good(self):
        tick = [0]
        count = [0]
        def collect():
            count[0] += 1
            if count[0] == 2:
                raise OSError('private diagnostic')
            return {'x': [1]}
        c = StatusCache(collect, interval=2, stale_after=5, clock=lambda: tick[0])
        c.refresh(); wait_idle(c)
        tick[0] = 3
        c.refresh(); wait_idle(c)
        s = c.snapshot()
        self.assertEqual(s['state'], 'stale')
        self.assertEqual(s['data'], {'x': [1]})
        self.assertEqual(s['age_seconds'], 3)
        self.assertNotIn('private', str(s))
        tick[0] = 6
        c.refresh(); wait_idle(c)
        self.assertEqual(c.snapshot()['state'], 'current')

    def test_snapshot_is_copy(self):
        c = StatusCache(lambda: {'nested': [1]})
        c.refresh(); wait_idle(c)
        c.snapshot()['data']['nested'].append(2)
        self.assertEqual(c.snapshot()['data']['nested'], [1])

    def test_invalid_collection(self):
        c = StatusCache(lambda: 'invalid')
        c.refresh(); wait_idle(c)
        self.assertEqual(c.snapshot()['state'], 'unavailable')
        self.assertIsNone(c.snapshot()['data'])

    def test_interval(self):
        c = StatusCache(lambda: {}, interval=5, stale_after=10)
        self.assertTrue(c.refresh()); wait_idle(c)
        self.assertFalse(c.refresh())
        with self.assertRaises(ValueError):
            StatusCache(lambda: {}, interval=10, stale_after=5)

    def test_old_snapshot_while_refreshing(self):
        tick = [0]
        hold = threading.Event()
        calls = [0]
        def collect():
            calls[0] += 1
            if calls[0] > 1:
                hold.wait(2)
            return {'ok': True}
        c = StatusCache(collect, interval=1, stale_after=2, clock=lambda: tick[0])
        self.addCleanup(hold.set)
        c.refresh(); wait_idle(c)
        tick[0] = 4
        self.assertTrue(c.snapshot()['stale'])
        hold.set(); wait_idle(c)
        self.assertFalse(c.snapshot()['stale'])


class MetricsTests(unittest.TestCase):
    def test_measured(self):
        m = inference_metrics('ollama', {'done': True, 'eval_count': 80, 'eval_duration': 2_000_000_000, 'prompt_eval_count': 120}, 3.2, 400)
        self.assertEqual(m['tokens_per_second'], 40)
        self.assertEqual(m['context_pct'], 50)
        self.assertEqual(m['wall_seconds'], 3.2)
        self.assertTrue(m['context_estimate'])

    def test_native_no_invented_utilization(self):
        m = inference_metrics('native', {'done': True, 'eval_count': 10}, 1.2, 100)
        self.assertIsNone(m['generated_tokens'])
        self.assertIsNone(m['context_pct'])
        self.assertEqual(m['wall_seconds'], 1.2)

    def test_invalid_numbers(self):
        m = inference_metrics('ollama', {'done': True, 'eval_count': True, 'eval_duration': -1}, float('nan'), 100)
        self.assertIsNone(m['wall_seconds'])
        self.assertIsNone(m['tokens_per_second'])

    def test_incomplete_response(self):
        self.assertIsNone(inference_metrics('ollama', {'done': False, 'eval_count': 9})['generated_tokens'])

    def test_over_capacity(self):
        m = inference_metrics('ollama', {'done': True, 'eval_count': 20, 'prompt_eval_count': 100}, context_capacity=100)
        self.assertEqual(m['context_pct'], 100)
        self.assertTrue(m['context_over_capacity'])

    def test_missing_duration(self):
        m = inference_metrics('ollama', {'done': True, 'eval_count': 0})
        self.assertEqual(m['generated_tokens'], 0)
        self.assertIsNone(m['tokens_per_second'])


if __name__ == '__main__':
    unittest.main()
