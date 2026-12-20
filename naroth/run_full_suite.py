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
GATE_VERSION = 'seth-suite-doctor-gate-r46'
PRODUCER_VERSION = 'seth-run-full-suite-r46'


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


def _module_result_map(entries):
    counts = {}
    for entry in entries:
        test = entry[0] if isinstance(entry, tuple) else entry
        module = getattr(test.__class__, '__module__', '')
        counts[module] = counts.get(module, 0) + 1
    return counts


def _module_evidence_lines(files, counts, result, import_failed):
    failed = _module_result_map(result.failures)
    errors = _module_result_map(result.errors)
    skipped = _module_result_map(result.skipped)
    lines = []
    for path in files:
        relative = path.relative_to(ROOT)
        rel = relative.as_posix()
        module = '.'.join(relative.with_suffix('').parts)
        total = counts.get(module, 0)
        failed_count = failed.get(module, 0)
        error_count = errors.get(module, 0)
        skipped_count = skipped.get(module, 0)
        passed = max(0, total - failed_count - error_count - skipped_count)
        if total == 0:
            status = ('import-error'
                      if any(module == item or module.endswith('.' + item)
                             or path.stem == item for item in import_failed)
                      else 'empty')
        elif failed_count or error_count:
            status = 'fail'
        elif skipped_count == total:
            status = 'skipped'
        else:
            status = 'pass'
        lines.append(f'Module-Tests: {rel} {total} passed={passed} failed={failed_count} '
                     f'errors={error_count} skipped={skipped_count} result={status}')
    return lines


def _git_state():
    head_proc = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', '--verify', 'HEAD'],
                               capture_output=True, text=True, check=False)
    head = head_proc.stdout.strip().lower()
    if head_proc.returncode != 0 or len(head) != 40 or any(
            char not in '0123456789abcdef' for char in head):
        head = 'unbound'
    status_proc = subprocess.run(['git', '-C', str(ROOT), 'status', '--porcelain',
                                  '--untracked-files=normal'],
                                 capture_output=True, text=True, check=False)
    dirty = status_proc.returncode == 0 and bool(status_proc.stdout.strip())
    return head, dirty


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
    head, dirty = _git_state()
    dirty_text = 'yes' if dirty else 'no'
    suite = unittest.defaultTestLoader.discover(str(ROOT), pattern="test_*.py", top_level_dir=str(ROOT))
    counts, import_failed = _suite_test_counts(suite)
    print()
    print(f'Run-Start: {start_epoch:.6f} commit={head} dirty={dirty_text}')
    print(f'Gate-Version: {GATE_VERSION}')
    print(f'Producer-Version: {PRODUCER_VERSION}')
    print('Run-Mode: full-discovery')
    print(f'Discovery-Root: {ROOT}')
    print('Discovery-Pattern: test_*.py')
    files = _discoverable_test_files(ROOT)
    print(f'Discovery-Modules: {len(files)}')
    for path in files:
        print(f'Discovery-Module: {path.relative_to(ROOT).as_posix()}')
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    elapsed = time.monotonic() - start
    total = result.testsRun
    failed = len(result.failures)
    errors = len(result.errors)
    skipped = len(result.skipped)
    passed = total - failed - errors - skipped
    for line in _module_evidence_lines(files, counts, result, import_failed):
        print(line)
    for module in import_failed:
        print(f'Import-Failed: {module}')
    if head != 'unbound':
        print(f'\nCommit: {head}')
    print(f'Dirty: {dirty_text}')
    print(
        f"\nSummary: total={total} passed={passed} failed={failed} "
        f"errors={errors} skipped={skipped} time={elapsed:.2f}s "
        f"commit={head} dirty={dirty_text}"
    )
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
