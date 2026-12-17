import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import project_logs as pl


class ProjectLogsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, name, body):
        p = self.root/name
        p.write_bytes(body.encode() if isinstance(body,str) else body)
        return p

    def test_signal_grouping_and_context(self):
        p = self.write('a.log', 'setup\nloading\n11-28 18:00:01.123 111 222 F libc: Fatal signal 11 (SIGSEGV), code 1, fault addr 0x1234 in tid 222 (UnityMain), pid 111 (game)\n11-28 18:00:01.125 111 222 F DEBUG: #00 pc 00001abc /lib/libunity.so\ntrace end\n11-28 18:00:02.123 333 444 F libc: Fatal signal 11 (SIGSEGV), code 1, fault addr 0xabcd in tid 444 (UnityMain), pid 333 (game)\n')
        r = pl.read_log(p); g = r['groups'][0]
        self.assertEqual((r['matched_lines'],r['unique_groups'],r['stack_frame_lines']),(2,1,1))
        self.assertEqual((g['count'],g['first_line'],g['last_line']),(2,3,6))
        self.assertEqual([x['line'] for x in g['before']],[1,2])
        self.assertIn('libunity.so',g['after'][0]['text'])
        self.assertEqual(r['sha256'],hashlib.sha256(p.read_bytes()).hexdigest())

    def test_preserve_signal_code_and_process(self):
        p = self.write('b.log','Fatal signal 11 (SIGSEGV), code 1, fault addr 0x12\nFatal signal 11 (SIGSEGV), code 2, fault addr 0x12\nFatal signal 6 (SIGABRT), code 1, fault addr 0x12\n')
        self.assertEqual(pl.read_log(p)['unique_groups'],3)

    def test_unity_rust_and_brief(self):
        p = self.write('x.log','E/Unity( 42): NullReferenceException: Object reference not set\nE/Unity( 43): NullReferenceException: Object reference not set\nthread \'main\' panicked at src/lib.rs:2:3:\n[warning] retry\nE/Unity( 42): graphics initialization failed\n')
        r = pl.read_log(p)
        self.assertEqual(r['matched_lines'],5)
        self.assertEqual(r['unique_groups'],4)
        self.assertEqual({g['kind'] for g in r['groups']},{'exception','panic_or_abort','warning','error'})
        self.assertEqual(next(g for g in r['groups'] if g['kind']=='exception')['count'],2)

    def test_exception_traceback_headers_and_names(self):
        cases = [
            ("Traceback (most recent call last):", "exception"),
            ("Traceback (most recent call last)", "exception"),
            ("prefix Traceback (most recent call last): details", "exception"),
            ("Traceback (most recent call last)extra", None),
            ("notTraceback (most recent call last):", None),
            ("ValueErrorException: failed", "exception"),
            ("NullReferenceException: Object reference not set", "exception"),
            ("java.lang.NullPointerException", "exception"),
            ("uncaught exception: boom", "exception"),
            ("unhandled exception details", "exception"),
            ("uncaught exceptionish", None),
        ]
        for body, expected in cases:
            with self.subTest(body=body):
                self.assertEqual(pl.classify("", body, ""), expected)

    def test_terror_is_not_an_exception_name(self):
        self.assertIsNone(pl.classify("I","terror happened",""))
        self.assertEqual(pl.classify("","ValueError: failed",""),"exception")
        self.assertEqual(pl.classify("","java.lang.NullPointerException",""),"exception")

    def test_python_builtin_error_names(self):
        cases = [
            ("ValueError: diagnostic failure", "exception"),
            ("TypeError: diagnostic failure", "exception"),
            ("OSError: diagnostic failure", "exception"),
            ("RecursionError: diagnostic failure", "exception"),
            ("KeyError: diagnostic failure", "exception"),
            ("TypeErrorish: not a class", None),
            ("ordinary Error budget", None),
            ("ordinary error: report", None),
        ]
        for body, expected in cases:
            with self.subTest(body=body):
                self.assertEqual(pl.classify("", body, ""), expected)

    def test_panic_boundary_and_punctuation(self):
        cases = [
            ("panic: initialization failed", "panic_or_abort"),
            ("panic!", "panic_or_abort"),
            ("panicked: failure", "panic_or_abort"),
            ("thread 'main' panicked at src/lib.rs:2", "panic_or_abort"),
            ("fatal error: failed", "panic_or_abort"),
            ("abort message: details", "panic_or_abort"),
            ("aborted (core dumped)", "panic_or_abort"),
            ("companic: initialization failed", None),
            ("panic!extra", None),
            ("fatal errorless initialization", None),
        ]
        for body, expected in cases:
            with self.subTest(body=body):
                self.assertEqual(pl.classify("", body, ""), expected)

    def test_comparison_counts(self):
        a = self.write('a.log','error: one\nerror: one\nerror: two\nwarning: same\nerror: grew\n')
        b = self.write('b.log','error: one\nerror: three\nwarning: same\nerror: grew\nerror: grew\n')
        r = pl.report(b,a); changes = {g['signature']:g for g in r['comparison']['changes']}
        self.assertEqual(changes['error: one']['delta'],-1)
        self.assertEqual(changes['error: two']['status'],'absent_in_log')
        self.assertEqual(changes['error: three']['status'],'new_in_log')
        self.assertEqual(changes['warning: same']['status'],'unchanged')
        self.assertEqual(changes['error: grew']['status'],'increased')
        self.assertEqual(r['comparison']['counts'],{'previous':5,'current':5})

    def test_distant_and_bounded_stack_samples(self):
        p=self.write('a.log','Fatal signal 11\n'+'metadata\n'*20+'#00 pc 0001abcd /lib/libunity.so\n'*40)
        r=pl.read_log(p)
        self.assertEqual(r['stack_frame_lines'],40)
        self.assertEqual(r['stack_frame_samples'][0]['line'],22)
        self.assertEqual(len(r['stack_frame_samples']),32)
        self.assertEqual(r['omitted_stack_frame_lines'],8)

    def test_no_events_is_not_failure(self):
        r = pl.read_log(self.write('normal.log','boot\nready\n'))
        self.assertEqual((r['lines'],r['matched_lines'],r['groups']),(2,0,[]))

    def test_different_tags_and_hex_codes(self):
        p = self.write('a.log','E/Unity( 1): error: code 0x01\nE/Unity( 2): error: code 0x02\nE/Other( 1): error: code 0x01\n')
        self.assertEqual(pl.read_log(p)['unique_groups'],3)

    def test_line_truncation_is_explicit(self):
        r = pl.read_log(self.write('a.log','error: '+'x'*2000+'\n'))
        self.assertTrue(r['groups'][0]['sample']['truncated'])
        self.assertEqual(len(r['groups'][0]['sample']['text']),pl.SAMPLE_CHARS)

    def test_bounds_line(self):
        with self.assertRaises(ValueError): pl.read_log(self.write('a.log','x'*(pl.MAX_LINE+1)))

    def test_bounds_bytes_and_count(self):
        p = self.write('a.log','x\ny\n')
        with patch.object(pl,'MAX_BYTES',3), self.assertRaises(ValueError): pl.read_log(p)
        with patch.object(pl,'MAX_LINES',1), self.assertRaises(ValueError): pl.read_log(p)

    def test_bounds_group_count(self):
        p = self.write('a.log','error: one\nerror: two\n')
        with patch.object(pl,'MAX_GROUPS',1), self.assertRaises(ValueError): pl.read_log(p)

    def test_reject_binary_and_nonregular(self):
        with self.assertRaises(ValueError): pl.read_log(self.write('a.log',b'a\x00b'))
        with self.assertRaises(ValueError): pl.read_log(self.root)
        fifo=self.root/'pipe'; os.mkfifo(fifo)
        with self.assertRaises(ValueError): pl.read_log(fifo)
        link=self.root/'link'; link.symlink_to(self.write('real','text'))
        with self.assertRaises(OSError): pl.read_log(link)

    def test_no_paths_or_writes(self):
        p=self.write('privatefilename.log','error: one\n')
        before=p.read_bytes(); r=pl.report(p)
        self.assertNotIn(str(p),str(r)); self.assertNotIn(p.name,str(r)); self.assertEqual(p.read_bytes(),before)

    def test_unicode_replacement_and_timestamps(self):
        p=self.write('a.log',b'[12:01:02.123] error: failure\n12:01:03 error: failure\nother\xff\n')
        r=pl.read_log(p)
        self.assertEqual((r['unique_groups'],r['matched_lines'],r['replacement_characters']),(1,2,1))

if __name__=='__main__': unittest.main()
