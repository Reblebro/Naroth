import unittest
import composition63


class Composition63Tests(unittest.TestCase):
    def test_suggest_compiles_supported_grammar_and_rejects_other_text(self):
        prompt = '# sum of (a) and (product of (b) and (c))\ndef calc(a, b, c):\n    return '
        self.assertEqual(composition63.suggest(prompt), 'a + b * c')
        self.assertIsNone(composition63.suggest('def calc(a):\n    return '))
        self.assertIsNone(composition63.suggest('# sum of (a) and (b)\ndef calc(a, a):\n    return '))
        self.assertIsNone(composition63.suggest('# unknown of (a) and (b)\ndef calc(a, b):\n    return '))


if __name__ == '__main__':
    unittest.main()
