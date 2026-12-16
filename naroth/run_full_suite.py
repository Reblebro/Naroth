#!/usr/bin/env python3
"""Run the full Naroth test discovery suite and print a short summary."""
import importlib
import os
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
    suite = unittest.defaultTestLoader.discover(str(ROOT), pattern="test_*.py", top_level_dir=str(ROOT))
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    elapsed = time.monotonic() - start
    total = result.testsRun
    failed = len(result.failures)
    errors = len(result.errors)
    skipped = len(result.skipped)
    passed = total - failed - errors - skipped
    print(
        f"\nSummary: total={total} passed={passed} failed={failed} "
        f"errors={errors} skipped={skipped} time={elapsed:.2f}s"
    )
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
