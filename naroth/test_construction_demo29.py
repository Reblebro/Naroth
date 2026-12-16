import unittest
import calculation_demo28 as fixture
import construction_demo29 as demo


class ConstructionDemoTests(unittest.TestCase):
    def test_source_and_suite_build_real_reference_cases(self):
        src = fixture.source('return a+b', 2)
        self.assertEqual(src, 'def f(a,b):\n    return a+b\n')
        suite = demo.suite(src, [[-3, -1, 0, 2, 4]] * 2)
        self.assertEqual(suite['function'], 'f')
        self.assertEqual(len(suite['cases']), 25)
        self.assertIn({'args': [-3, -3], 'expected': -6}, suite['cases'])
        self.assertIn({'args': [4, 4], 'expected': 8}, suite['cases'])


if __name__ == '__main__':
    unittest.main()
