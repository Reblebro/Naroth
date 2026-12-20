#!/usr/bin/env python3
"""Run the full Naroth test discovery suite and print a short summary."""
import importlib
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REQUIRED = ("torch", "numpy")


def missing_packages():
    missing = []
    for name in REQUIRED:
        try:
            importlib.import_module(name)
        except ImportError:
            missing.append(name)
    return missing


def _suite_test_counts(suite):
    counts = {}
    import_failed = []

    def walk(item):
        try:
            children = iter(item)
        except TypeError:
            children = None
        if children is None:
            module = getattr(item.__class__, '__module__', '')
            method = getattr(item, '_testMethodName', None)
            if method and module == 'unittest.loader':
                import_failed.append(method)
            elif method:
                counts[module] = counts.get(module, 0) + 1
            return
        for child in children:
            walk(child)

    walk(suite)
    return counts, import_failed


def _discoverable_test_files(root):
    files = []

    def visit(directory):
        for child in sorted(directory.iterdir()):
            if child.is_file() and child.match('test_*.py'):
                files.append(child)
            elif child.is_dir() and child.name != '__pycache__' and (child / '__init__.py').is_file():
                visit(child)

    visit(root)
    return files


def main():
    missing = missing_packages()
    if missing:
        print("Missing required test packages: " + ", ".join(missing), file=sys.stderr)
        print("Install them with: python3 -m pip install -r docs/test-requirements.txt", file=sys.stderr)
        return 2
    os.chdir(ROOT)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    start = time.monotonic()
    start_epoch = time.time()
    suite = unittest.defaultTestLoader.discover(str(ROOT), pattern="test_*.py", top_level_dir=str(ROOT))
    counts, import_failed = _suite_test_counts(suite)
    print()
    print(f'Run-Start: {start_epoch:.6f}')
    print('Run-Mode: full-discovery')
    print(f'Discovery-Root: {ROOT}')
    print('Discovery-Pattern: test_*.py')
    files = _discoverable_test_files(ROOT)
    print(f'Discovery-Modules: {len(files)}')
    for path in files:
        relative = path.relative_to(ROOT)
        module = '.'.join(relative.with_suffix('').parts)
        print(f'Module-Tests: {relative.as_posix()} {counts.get(module, 0)}')
    for module in import_failed:
        print(f'Import-Failed: {module}')
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    elapsed = time.monotonic() - start
    total = result.testsRun
    failed = len(result.failures)
    errors = len(result.errors)
    skipped = len(result.skipped)
    passed = total - failed - errors - skipped
    head = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', '--verify', 'HEAD'],
                          capture_output=True, text=True, check=False).stdout.strip()
    if head:
        print(f'\nCommit: {head}')
    print(
        f"\nSummary: total={total} passed={passed} failed={failed} "
        f"errors={errors} skipped={skipped} time={elapsed:.2f}s"
    )
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
