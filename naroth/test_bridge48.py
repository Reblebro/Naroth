import json, os, subprocess, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import report_bridge as b
import project_logs as p

class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name); self.log = self.root / 'example.log'
        self.log.write_text('[pengu-jni] uncaught Dalvik exception in Lfoo;.a()V obj=681\n[pengu-vm] ClassLoader.loadClass missing Lsecret;\n[find-library] Missing: /home/private/file.so\n')
        self.dest = self.root / 'sync'; self.dest.mkdir()
    def test_summary_counts(self):
        r=b.snapshot('anubis',self.log)
        self.assertEqual(r['diagnostics']['matched_lines'],3)
        self.assertEqual(r['diagnostics']['kinds'],{'exception':1,'missing_dependency':2})
    def test_default_no_text(self):
        snap=b.snapshot('anubis',self.log)
        raw=b.encode(snap)
        self.assertEqual(snap['format'],'seth-report-bridge-v1')
        self.assertEqual(snap['project'],'anubis')
        self.assertEqual(snap['evidence_mode'],'summary')
        self.assertEqual(snap['diagnostics']['matched_lines'],3)
        self.assertEqual(snap['diagnostics']['kinds'],{'exception':1,'missing_dependency':2})
        decoded=json.loads(raw)
        self.assertEqual(decoded['format'],'seth-report-bridge-v1')
        self.assertEqual(decoded['project'],'anubis')
        self.assertEqual(decoded['diagnostics']['matched_lines'],3)
        for token in (b'Lsecret',b'/home/private',b'obj=681',b'Lfoo;',b'pengu-jni'):
            self.assertNotIn(token,raw)
    def test_explicit_evidence(self):
        self.assertIn(b'/home/private',b.encode(b.snapshot('anubis',self.log,include_evidence=True)))
    def test_publish_unchanged(self):
        raw=b.encode(b.snapshot('anubis',self.log)); self.assertTrue(b.publish(self.dest,'anubis',raw))
        target=self.dest/'anubis.json'; before=target.stat()
        self.assertFalse(b.publish(self.dest,'anubis',raw)); self.assertEqual(target.stat().st_ino,before.st_ino)
        self.assertEqual(target.stat().st_mtime_ns,before.st_mtime_ns); self.assertEqual(target.read_bytes(),raw)
    def test_changed_report_replaces(self):
        b.publish(self.dest,'anubis',b'{"old":1}'); self.assertTrue(b.publish(self.dest,'anubis',b'{"new":1}'))
        self.assertEqual(list(self.dest.iterdir()),[self.dest/'anubis.json']); self.assertEqual((self.dest/'anubis.json').read_bytes(),b'{"new":1}')
    def test_failure_preserves_old(self):
        b.publish(self.dest,'anubis',b'{"old":1}')
        with patch.object(b.os,'replace',side_effect=OSError('simulated failure')):
            with self.assertRaises(OSError): b.publish(self.dest,'anubis',b'{"new":1}')
        self.assertEqual((self.dest/'anubis.json').read_bytes(),b'{"old":1}'); self.assertEqual(len(list(self.dest.iterdir())),1)
    def test_symlink_destination_file(self):
        (self.dest/'anubis.json').symlink_to(self.log); before=self.log.read_bytes()
        with self.assertRaises(OSError): b.publish(self.dest,'anubis',b'{}')
        self.assertEqual(self.log.read_bytes(),before)
    def test_invalid_project_and_missing_dest(self):
        for name in ('../escape','a/b','UPPER','a'*41,''):
            with self.assertRaises(ValueError): b.snapshot(name,self.log)
            with self.assertRaises(ValueError): b.publish(self.dest,name,b'{}')
        with self.assertRaises(OSError): b.publish(self.root/'missing','anubis',b'{}')
        with self.assertRaises(ValueError): b.snapshot('anubis')
    def test_git_local_head(self):
        repo=self.root/'repo'; repo.mkdir()
        def git(*args): return subprocess.check_output(['git','-C',str(repo),*args],stderr=subprocess.DEVNULL,text=True).strip()
        git('init','-q'); git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','--allow-empty','-qm','first')
        expected=git('rev-parse','HEAD')
        with patch.dict(os.environ,{'GIT_DIR':'/nonexistent'}): r=b.snapshot('scale',repo=repo)
        self.assertEqual(r['repository']['head'],expected); self.assertNotIn(str(repo),json.dumps(r))
        git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','--allow-empty','-qm','second')
        self.assertNotEqual(b.revision(repo)['head'],expected)
    def test_git_invalid(self):
        with self.assertRaises(ValueError): b.revision(self.dest)
    def test_watch_limits(self):
        for args in (['--watch','1','--destination',str(self.dest)],['--watch','30'],['--watch','30','--destination',str(self.dest),'--include-evidence']):
            with self.assertRaises(SystemExit) as err: b.main(['--project','anubis','--log',str(self.log),*args])
            self.assertEqual(err.exception.code,2)
    def test_watch_updates(self):
        old = self.log.read_text()
        def sleep_once(seconds):
            if self.log.read_text() == old:
                self.log.write_text(old + '[pengu-jni] uncaught Dalvik exception in Lfoo;.a()V obj=681\n')
            else:
                raise KeyboardInterrupt
        with patch.object(b.time,'sleep',side_effect=sleep_once):
            self.assertEqual(b.main(['--project','anubis','--log',str(self.log),'--destination',str(self.dest),'--watch','30']),0)
        self.assertEqual(json.loads((self.dest/'anubis.json').read_text())['diagnostics']['matched_lines'],4)
    def test_input_output_collision(self):
        target=self.dest/'anubis.json'; target.write_text('original')
        with self.assertRaises(SystemExit):
            b.main(['--project','anubis','--log',str(target),'--destination',str(self.dest)])
        self.assertEqual(target.read_text(),'original')
    def test_dalvik_trace_not_exception(self):
        level,tag,body=p.split_line('[pengu-jni] GetMethodID Lfoo;.a()V'); self.assertIsNone(p.classify(level,body,tag))
        level,tag,body=p.split_line('[pengu-jni] uncaught Dalvik exception in Lfoo;.a()V'); self.assertEqual(p.classify(level,body,tag),'exception')
        self.assertIsNone(p.classify('','ordinary text uncaught Dalvik exception in Lfoo;.a()V',''))
if __name__=='__main__': unittest.main()
