#!/usr/bin/env python3
"""Build the 6-file, 8-test demo fixture repo in a scratch folder."""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/nv3/scratch/demoapp")

FILES = {
    "app/__init__.py": '''"""Tiny demo app for the write-task check."""

__version__ = "1.0.0"
''',
    "app/greeter.py": '''"""Greeting helpers."""

from app.textfmt import clean


def greet(name):
    return "Hello, " + clean(name) + "!"


def farewell(name):
    return "Goodbye, " + clean(name) + "."


def shout(text):
    return clean(text).upper() + "!"
''',
    "app/textfmt.py": '''"""Text helpers."""


def clean(text):
    return text.strip()


def initials(name):
    parts = clean(name).split()
    return "".join(part[0].upper() for part in parts)


def slugify(title):
    words = clean(title).lower().split()
    return "-".join(words)
''',
    "app/pricing.py": '''"""Price helpers."""

CURRENCY = "USD"
TAX_RATE = 0.10


def subtotal(items):
    return sum(items)


def with_tax(amount):
    return round(amount * (1 + TAX_RATE), 2)


def format_price(amount):
    return CURRENCY + " " + f"{amount:.2f}"
''',
    "app/empty.py": "",
    "test_app.py": '''"""Tests for the demo app."""

import unittest

from app import greeter, pricing, textfmt


class GreeterTests(unittest.TestCase):
    def test_greet(self):
        self.assertEqual(greeter.greet(" Ada "), "Hello, Ada!")

    def test_farewell(self):
        self.assertEqual(greeter.farewell("Ada"), "Goodbye, Ada.")

    def test_shout(self):
        self.assertEqual(greeter.shout(" hi "), "HI!")


class TextFmtTests(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(textfmt.clean("  ada  "), "ada")

    def test_initials(self):
        self.assertEqual(textfmt.initials("ada lovelace"), "AL")

    def test_slugify(self):
        self.assertEqual(textfmt.slugify(" Hello World "), "hello-world")


class PricingTests(unittest.TestCase):
    def test_with_tax(self):
        self.assertEqual(pricing.with_tax(100), 110.0)

    def test_currency(self):
        self.assertEqual(pricing.CURRENCY, "USD")
        self.assertEqual(pricing.format_price(10), "USD 10.00")


if __name__ == "__main__":
    unittest.main()
''',
    ".naroth.json": '{"test":["python3","-B","-m","unittest","discover","-q"]}\n',
}


def main():
    if ROOT.exists():
        shutil.rmtree(ROOT)
    for rel, text in FILES.items():
        path = ROOT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    for args in (
        ["git", "init", "-q", "-b", "main"],
        ["git", "config", "user.email", "fixture@example.invalid"],
        ["git", "config", "user.name", "Fixture"],
        ["git", "add", "-A"],
        ["git", "commit", "-q", "-m", "Base demo app with 6 files and 8 tests"],
    ):
        subprocess.run(args, cwd=str(ROOT), check=True)
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=str(ROOT), check=True,
        capture_output=True, text=True).stdout.strip()
    print("base", head)
    for path in sorted(ROOT.rglob("*")):
        if ".git" in path.parts or path.is_dir():
            continue
        print(path.relative_to(ROOT), path.stat().st_size)


if __name__ == "__main__":
    main()
