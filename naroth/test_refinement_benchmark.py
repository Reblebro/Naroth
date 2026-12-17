import tempfile
import unittest
import zipfile
from pathlib import Path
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


if __name__ == '__main__':
    unittest.main()
