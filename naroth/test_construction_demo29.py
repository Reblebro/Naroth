import io,json,os,tempfile,unittest
from contextlib import redirect_stdout
from pathlib import Path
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
    def test_cli_writes_local_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            previous=os.getcwd();out=io.StringIO()
            try:
                os.chdir(tmp)
                with redirect_stdout(out):demo.main()
                self.assertTrue(Path('self-development-v29.json').is_file())
                report=json.loads(Path('self-development-v29.json').read_text())
            finally:os.chdir(previous)
            self.assertEqual(report['summary']['tasks'],12)
            self.assertEqual(len(report['rows']),12)
            self.assertEqual(report['summary']['validated'],sum(r['report']['status']=='validated_proposal' for r in report['rows']))
            self.assertEqual(report['summary']['audit_matched'],sum(r['audit'] is not None and r['audit']['status']=='domain_matched' for r in report['rows']))
            self.assertIn('12',out.getvalue())


if __name__ == '__main__':
    unittest.main()
