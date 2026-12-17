import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
import calculation_exercise as ce
import calculation_practice as cp


class CalculationCliTests(unittest.TestCase):
    def test_exercise_main_uses_real_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            src = base / 'source.py'; src.write_text('def f(a,b):\n    return a-b\n')
            ref = base / 'reference.py'; ref.write_text('def f(a,b):\n    return a+b\n')
            def spec(name, rows):
                p = base / name
                p.write_text(json.dumps({'function': 'f', 'cases': [{'args': list(a), 'expected': v} for a, v in rows]}))
                return p
            fit = spec('fit.json', [((5, 6), 11), ((7, 8), 15), ((-5, 2), -3)])
            held = spec('held.json', [((9, 1), 10), ((10, -3), 7), ((-8, 4), -4)])
            dom = base / 'domain.json'; dom.write_text(json.dumps([list(range(-4, 5)), list(range(-4, 5))]))
            old = sys.argv
            sys.argv = ['calculation_exercise.py', 'calculation-exercise', str(src), str(fit), str(held), str(ref), str(dom)]
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    ce.main()
            finally:
                sys.argv = old
        r = json.loads(buf.getvalue())
        self.assertEqual(r['status'], 'domain_matched')
        self.assertEqual(r['proposal']['status'], 'validated_proposal')
        self.assertEqual(r['final_review']['status'], 'domain_matched')
        self.assertEqual(r['live_edits'], 0)

    def test_practice_main_json_report(self):
        old = sys.argv
        sys.argv = ['calculation_practice.py', 'calculation-practice', '--json']
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                rc = cp.main()
        finally:
            sys.argv = old
        self.assertEqual(rc, 0)
        r = json.loads(buf.getvalue())
        self.assertEqual(r['total'], len(cp.TASKS))
        self.assertEqual(r['solved'], len(cp.TASKS))
        self.assertEqual(len(r['tasks']), len(cp.TASKS))
        for row in r['tasks']:
            self.assertEqual(row['report']['status'], 'domain_matched')
            self.assertEqual(row['oracle_counts']['after'], row['oracle_counts']['total'])
            self.assertEqual(row['report']['live_edits'], 0)


if __name__ == '__main__':
    unittest.main()
