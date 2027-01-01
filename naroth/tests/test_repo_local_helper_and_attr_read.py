import ast
import unittest

import code_gate69


class TestRepoLocalHelperAndAttrRead(unittest.TestCase):
    def _helper(self, body="    return value\n"):
        src = "def get_level(name):\n" + body
        return ast.parse(src).body[0]

    def _func(self, src):
        return ast.parse(src).body[0]

    def test_attr_read_and_repo_helper_validates(self):
        helper = self._helper("    if name not in ('a',):\n        raise ValueError('bad')\n    return name\n")
        helper._repo_globals = {"value", "ValueError"}
        helper._repo_exceptions = ("ValueError",)
        helpers = {"levels": {"get_level": helper}, "levels.get_level": helper}
        func = self._func(
            "def f(level):\n"
            "    spec = levels.get_level(level)\n"
            "    return spec.name\n"
        )
        ok = code_gate69.validate_function(
            func, "f", ["level"], set(), {}, helpers,
        )
        self.assertTrue(ok)

    def test_attribute_store_refused(self):
        func = self._func(
            "def f(x):\n"
            "    x.name = 1\n"
            "    return x\n"
        )
        with self.assertRaises(ValueError):
            code_gate69.validate_function(func, "f", ["x"], set(), {}, {})

    def test_repo_local_helper_forbidden_body_refused(self):
        helper = self._helper("    import os\n    return os.getcwd()\n")
        helper._repo_globals = set()
        helper._repo_exceptions = ()
        helpers = {"levels": {"get_level": helper}, "levels.get_level": helper}
        func = self._func(
            "def f(level):\n"
            "    spec = levels.get_level(level)\n"
            "    return spec\n"
        )
        with self.assertRaises(ValueError):
            code_gate69.validate_function(
                func, "f", ["level"], set(), {}, helpers,
            )

    def test_helper_source_missing_refused(self):
        func = self._func(
            "def f(level):\n"
            "    spec = levels.get_level(level)\n"
            "    return spec\n"
        )
        with self.assertRaises(ValueError):
            code_gate69.validate_function(
                func, "f", ["level"], set(), {}, {},
            )


if __name__ == "__main__":
    unittest.main()
