import tempfile
from pathlib import Path
import subprocess
import unittest
import build_report as b
from report_bridge import encode, publish

FIXTURE = b'''src/game.cpp:42:7: error: 'hidden' was not declared in this scope
src/game.cpp:45:2: warning: unused variable
src/game.cpp:42:7: note: candidate here
src/main.cpp:8:10: fatal error: library.h: No such file or directory
C:\\Users\\private\\src\\main.cpp(15,2): error C2664: cannot convert argument
2>src/game.cpp(9,1): error C2143: syntax error
/usr/bin/ld: undefined reference to `hello'
collect2: error: ld returned 1 exit status
[unrelated progress text]
'''

class BuildReportTests(unittest.TestCase):
    def test_missing_file_diagnostics(self):
        cases = [
            ("Cannot open source file: 'main.cpp'", 'fatal error', 'missing_file'),
            ("cannot open source file: 'other.c'", 'error', 'missing_file'),
            ("Cannot open include file: 'header.h'", 'fatal error', 'missing_file'),
            ("cannot open source window", 'fatal error', 'other_fatal_error'),
            ("cannot open source directory", 'fatal error', 'other_fatal_error'),
            ("syntax error", 'fatal error', 'syntax'),
            ("library.h: No such file or directory", 'fatal error', 'missing_file'),
            ("header.h: file not found", 'fatal error', 'missing_file'),
        ]
        for message, kind, expected in cases:
            with self.subTest(message=message):
                self.assertEqual(b.classify(message, kind), expected)

    def test_counts(self):
        x=b.analyze(FIXTURE)
        self.assertEqual(x['recognized_lines'],8)
        self.assertEqual(x['kinds'],{'error':3,'warning':1,'note':1,'fatal error':1,'linker':2})
        self.assertEqual(x['categories']['missing_file'],1)
        self.assertEqual(x['categories']['undeclared_name'],1)
        self.assertEqual(x['categories']['type_mismatch'],1)
        self.assertEqual(x['categories']['syntax'],1)
    def test_privacy(self):
        s=encode(b.analyze(FIXTURE))
        for secret in (b'private',b'hidden',b'library.h',b'game.cpp',b'hello'):
            self.assertNotIn(secret,s)
    def test_paths_opt_in(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/'src').mkdir(); (p/'src/game.cpp').touch()
            x=b.analyze(FIXTURE,p,True)
            self.assertEqual(x['events'][0]['source'],'src/game.cpp')
            self.assertEqual(x['events'][0]['line'],42)
            self.assertNotIn('source',x['events'][4])
            self.assertNotIn('source',x['events'][3])
            self.assertEqual(x['events'][5]['source'],'src/game.cpp')
    def test_escape(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/'repo').mkdir(); (p/'external.cpp').touch(); (p/'repo/link.cpp').symlink_to(p/'external.cpp')
            self.assertIsNone(b.source_location('../external.cpp',p/'repo'))
            self.assertIsNone(b.source_location('link.cpp',p/'repo'))
            self.assertIsNone(b.source_location(str(p/'external.cpp'),p/'repo'))
    def test_ansi(self):
        self.assertEqual(b.analyze(b'\x1b[31msrc/a.cpp:1: error: bad\x1b[0m')['recognized_lines'],1)
    def test_limits(self):
        x=b.analyze(b'a.cpp:1: error: bad\n'*140+b'a'*17000)
        self.assertEqual(len(x['events']),128)
        self.assertEqual(x['omitted_events'],12)
        self.assertEqual(x['overlong_lines_skipped'],1)
    def test_empty(self):
        self.assertEqual(b.analyze(b'')['recognized_lines'],0)
    def test_snapshot_and_publish(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); repo=p/'repo'; repo.mkdir(); out=p/'sync'; out.mkdir(); log=p/'build.log'; log.write_bytes(FIXTURE)
            def git(*args): return subprocess.check_output(['git','-C',str(repo),*args],stderr=subprocess.DEVNULL).decode().strip()
            git('init'); git('-c','user.name=Test','-c','user.email=test@example.invalid','commit','--allow-empty','-m','base')
            s=b.snapshot('scale-build',repo,log,1)
            self.assertEqual(s['repository']['head'],git('rev-parse','HEAD'))
            self.assertEqual(s['reported_exit_code'],1)
            raw=encode(s); self.assertTrue(publish(out,'scale-build',raw)); self.assertFalse(publish(out,'scale-build',raw))
            log.write_bytes(b'')
            self.assertTrue(publish(out,'scale-build',encode(b.snapshot('scale-build',repo,log,0))))
            with self.assertRaises(ValueError): b.snapshot('scale-build',repo,log,256)
    def test_fifo(self):
        import os
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'fifo'; os.mkfifo(p)
            with self.assertRaises(ValueError): b.read_log(p)
    def test_input_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); log=p/'scale-build.json'; log.write_text('test')
            self.assertEqual(b.main(['--project','scale-build','--repo',d,'--log',str(log),'--destination',d]),2)
            self.assertEqual(log.read_text(),'test')

if __name__=='__main__': unittest.main()
