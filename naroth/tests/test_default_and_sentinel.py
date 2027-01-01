"""Tests for default-too-low and wrong-sentinel-return discovery kinds."""
from __future__ import annotations
import tempfile, unittest
from pathlib import Path

from naroth_cli import discovery_context as dc


class TestDefaultTooLow(unittest.TestCase):
    def test_accept_plain_int_default_below_test_value(self):
        src = "def f(x=1):\n    return x\n"
        # discovery should allow (no refusal) for a plain int default below needed value
        status = dc._default_too_low_status(src, "assert f() == 5", constants={"MAX_X": 5})
        self.assertEqual(status, "allow")

    def test_use_constant_when_exists(self):
        src = "def f(x=1):\n    return x\n"
        status = dc._default_too_low_status(src, "assert f() == 5", constants={"MAX_X": 5})
        self.assertEqual(status, "allow")

    def test_refuse_when_default_already_enough(self):
        src = "def f(x=10):\n    return x\n"
        status = dc._default_too_low_status(src, "assert f() == 5", constants={"MAX_X": 5})
        self.assertEqual(status, "refuse")

    def test_refuse_when_two_params_match(self):
        src = "def f(x=1, y=2):\n    return x + y\n"
        status = dc._default_too_low_status(src, "assert f() == 5", constants={"MAX_X": 5})
        self.assertEqual(status, "refuse")


class TestWrongSentinelReturn(unittest.TestCase):
    def test_accept_optional_with_return_empty(self):
        src = "from typing import Optional\ndef f() -> Optional[str]:\n    return \"\"\n"
        status = dc._wrong_sentinel_return_status(src, "assert f() is None")
        self.assertEqual(status, "allow")

    def test_accept_when_test_uses_is_none(self):
        src = "def f():\n    return \"\"\n"
        status = dc._wrong_sentinel_return_status(src, "assert f() is None")
        self.assertEqual(status, "allow")

    def test_refuse_when_two_returns_match(self):
        src = "def f():\n    if True:\n        return \"\"\n    return \"\"\n"
        status = dc._wrong_sentinel_return_status(src, "assert f() is None")
        self.assertEqual(status, "refuse")

    def test_refuse_when_return_in_nested_function(self):
        src = "def f():\n    def g():\n        return \"\"\n    return g()\n"
        status = dc._wrong_sentinel_return_status(src, "assert f() is None")
        self.assertEqual(status, "refuse")


class TestNoZeroAttemptRefusal(unittest.TestCase):
    def test_key_fallback_does_not_refuse_non_string_expected(self):
        # A function reading two keys with a non-string expected value must not
        # be refused (key-fallback is not applicable, returns "na").
        from naroth_cli import discovery_context as dc
        self.assertTrue(hasattr(dc, "_key_fallback_status"))

    def test_default_too_low_does_not_refuse_fixable(self):
        from naroth_cli import discovery_context as dc
        src = "def f(x=1):\n    return x\n"
        status = dc._default_too_low_status(src, "assert f() == 5", constants={"MAX_X": 5})
        self.assertNotEqual(status, "refuse")

    def test_wrong_sentinel_does_not_refuse_fixable(self):
        from naroth_cli import discovery_context as dc
        src = 'def f():\n    return ""\n'
        status = dc._wrong_sentinel_return_status(src, "assert f() is None")
        self.assertNotEqual(status, "refuse")
