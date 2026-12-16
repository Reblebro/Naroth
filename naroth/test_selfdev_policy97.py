import importlib.util
import tempfile
import unittest
from pathlib import Path
import selfdev_policy97 as policy


class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, name, text):
        path = self.root/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def test_view_and_regression_are_derived_from_imports(self):
        self.write('target.py', 'import dep\n')
        self.write('dep.py', 'import os\n')
        self.write('unrelated.py', 'x = 1\n')
        self.write('test_target.py', 'import target\n')
        self.write('test_dep.py', 'import dep\n')
        self.write('test_mixed.py', 'import target\nimport unrelated\n')
        self.write('test_unrelated.py', 'import unrelated\n')
        self.write('tests/__init__.py', '')
        self.write('tests/test_nested.py', 'import dep\n')
        self.assertEqual(policy.discover_view(self.root, targets=('target.py',)), ('dep.py', 'target.py'))
        self.assertEqual(
            policy.discover_regression_modules(self.root, view=('dep.py', 'target.py')),
            ('test_dep.py', 'test_target.py', 'tests/test_nested.py'))
        self.assertEqual(policy.module_name('tests/test_nested.py'), 'tests.test_nested')

    def test_real_repo_scope_covers_probes_and_real_tests(self):
        for probe in policy.PROBES:
            self.assertIn(probe.path, policy.VIEW)
        self.assertLessEqual(len(policy.VIEW), policy.MAX_VIEW_MODULES)
        self.assertGreater(len(policy.REGRESSION_MODULES), 3)
        for name in ('collaboration_dashboard.py', 'project_structure.py'):
            self.assertIn(name, policy.VIEW)
        for name in ('test_bridge48.py', 'test_build_report49.py', 'test_hardware_refactor.py',
                     'test_project_logs44.py', 'tests/test_collaboration46.py',
                     'tests/test_crash_frames45.py', 'tests/test_pengu47.py'):
            self.assertIn(name, policy.REGRESSION_MODULES)
        self.assertLessEqual(len(policy.REGRESSION_MODULES), policy.MAX_REGRESSION_MODULES)
        self.assertEqual(policy.regression_exclusions('test_build_report49.py'), ('test_snapshot_and_publish',))
        self.assertEqual(policy.regression_exclusions('tests/test_collaboration46.py'), ('test_http_read_only',))
        self.assertEqual(policy.regression_exclusions('tests/test_pengu47.py'), ('test_dashboard_query',))
        self.assertEqual(policy.regression_exclusions('test_project_logs44.py'), ())
        if importlib.util.find_spec('torch') is None:
            self.assertNotIn('test_runtime.py', policy.REGRESSION_MODULES)
            self.assertIn('torch', policy.SCOPE_SKIPPED.get('test_runtime.py', ''))

    def test_scope_expands_satisfiable_test_imports_and_reports_skips(self):
        self.write('target.py', 'import dep\n')
        self.write('dep.py', 'x = 1\n')
        self.write('helper.py', 'import os\n')
        self.write('test_target.py', 'import target\nimport helper\n')
        self.write('test_missing.py', 'import target\nimport definitely_missing_module_xyz\n')
        view, modules, skipped = policy.discover_scope_details(self.root, targets=('target.py',))
        self.assertEqual(view, ('dep.py', 'helper.py', 'target.py'))
        self.assertEqual(modules, ('test_target.py',))
        self.assertIn('definitely_missing_module_xyz', skipped.get('test_missing.py', ''))

    def test_scope_budgets_and_missing_target_fail_closed(self):
        self.write('target.py', 'import dep\n')
        self.write('dep.py', 'x = 1\n')
        self.write('test_target.py', 'import target\n')
        self.write('test_dep.py', 'import dep\n')
        with self.assertRaises(ValueError):
            policy.discover_view(self.root, targets=('missing.py',))
        with self.assertRaises(ValueError):
            policy.discover_view(self.root, targets=('target.py',), max_modules=1)
        with self.assertRaises(ValueError):
            policy.discover_regression_modules(self.root, view=('dep.py', 'target.py'), max_test_files=1)
        with self.assertRaises(ValueError):
            policy.module_name('../escape.py')


if __name__ == '__main__':
    unittest.main()
