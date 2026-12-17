import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
import intelligence
import refinement_benchmark
import refinement15_benchmark


class RefinementBenchmarkTests(unittest.TestCase):
    def test_run_indexes_archive_and_reports_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / 'source.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('src/game-expedition.cpp', '// witness pose\nint main(){return 0;}\n')
                z.writestr('README.md', 'witness pose\n')
            result = refinement_benchmark.run(archive)
        self.assertEqual(result['indexed'], 2)
        self.assertEqual(result['initial_cache'], {'hits': 0, 'misses': 2})
        self.assertEqual(result['single_edit_cache'], {'hits': 1, 'misses': 1})
        self.assertEqual(result['restored_cache'], {'hits': 2, 'misses': 0})
        self.assertIn('src/game-expedition.cpp', result['search_spaced_identifier'])
        self.assertTrue(result['integrity'])
        self.assertGreaterEqual(result['cold_diagnostics_median_ms'], 0)
        self.assertGreaterEqual(result['warm_diagnostics_median_ms'], 0)
        self.assertIn('Temporary source archive copy', result['scope'])

    def test_fresh_returns_64_distinct_real_tasks(self):
        rows = refinement15_benchmark.fresh()
        self.assertEqual(len(rows), 64)
        self.assertEqual(len({p for p, e in rows}), 64)
        self.assertTrue(all(isinstance(p, str) and isinstance(e, str) and p.endswith('return ')
                            for p, e in rows))

    def test_run_small_real_group_subset(self):
        real = intelligence.groups(True)
        small = {k: real[k][:1] for k in ('plain', 'reference', 'reference_fresh', 'composition')}
        fresh = refinement15_benchmark.fresh()[:1]
        with patch.object(refinement15_benchmark.intelligence, 'groups', lambda *a, **k: small), \
                patch.object(refinement15_benchmark, 'fresh', lambda: list(fresh)):
            result = refinement15_benchmark.run()
        expected = ('plain', 'reference', 'reference_fresh', 'composition', 'new_structures')
        self.assertEqual(set(result['groups']), set(expected))
        self.assertTrue(all(result['groups'][k]['total'] == 1 for k in expected))
        self.assertEqual(result['groups']['plain']['old'], 1)
        self.assertEqual(result['groups']['plain']['new'], 1)
        self.assertEqual(result['groups']['reference']['new'], 1)
        self.assertEqual(result['groups']['composition']['new'], 1)
        self.assertEqual(result['groups']['new_structures']['new'], 1)
        self.assertEqual(result['timing']['requests'], 3)
        self.assertEqual(len(result['model_hashes']), 2)
        self.assertTrue(all(len(v) == 64 for v in result['model_hashes'].values()))


if __name__ == '__main__':
    unittest.main()
