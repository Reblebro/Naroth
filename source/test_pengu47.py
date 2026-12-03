import http.client
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
import project_logs as p
import collaboration_dashboard as d

class PenguTests(unittest.TestCase):
    def read(self, lines):
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/'test.log'; f.write_text('\n'.join(lines)+'\n'); return p.read_log(f)
    def test_wrapped_levels(self):
        r=self.read(['[pengudroid:log] DEBUG berberis: trans#123 pc=0x1234','[pengudroid:log] INFO app: ready','[pengudroid:log] WARN app: retry','[pengudroid:log] ERROR app: failed','[pengudroid:log] FATAL app: stopped'])
        self.assertEqual(r['matched_lines'],3); self.assertEqual(r['coverage']['recognized_level_lines'],5)
    def test_vm_log_levels(self):
        r=self.read(['[pengu-vm:log/i] App: ready','[pengu-vm:log/e] Unity: failed']); self.assertEqual(r['matched_lines'],1); self.assertEqual(r['groups'][0]['tag'],'Unity')
    def test_unimplemented(self):
        r=self.read(['[pengu-vm] UNIMPLEMENTED method Lfoo;.a()V']*2); self.assertEqual(r['groups'][0]['kind'],'unimplemented'); self.assertEqual(r['groups'][0]['count'],2)
    def test_missing(self):
        r=self.read(['[pengu-vm] ClassLoader.loadClass missing Lfoo;','[find-library] Missing: /lib/foo.so']); self.assertEqual([g['kind'] for g in r['groups']],['missing_dependency']*2)
    def test_unavailable(self):
        r=self.read(['Media NDK is UNAVAILABLE: no exports.']); self.assertEqual(r['groups'][0]['kind'],'unavailable')
    def test_guest_fault(self):
        r=self.read(['[pengudroid:log] ERROR berberis: LowAddr fault: sig=11 si_addr=0xe8 si_code=1 guest_pc=0xabcd x0=0x0','[pengudroid:log] ERROR berberis: x2=0x0']); self.assertEqual(r['matched_lines'],2); self.assertEqual(r['berberis_low_address_faults']['count'],1); self.assertEqual(r['berberis_low_address_faults']['samples'][0],dict(line=1,signal=11,fault_address='0xe8',signal_code=1,guest_pc='0xabcd')); self.assertEqual(r['groups'][0]['kind'],'signal')
    def test_fault_sample_limit(self):
        with patch.object(p,'MAX_FRAME_SAMPLES',1):
            r=self.read(['[pengudroid:log] ERROR berberis: LowAddr fault: sig=11 si_addr=0xe8 si_code=1 guest_pc=0xabcd']*3)
        self.assertEqual(r['berberis_low_address_faults']['omitted'],2)
    def test_normal_method_traces(self):
        r=self.read(['[pengu-vm] invoke Lfoo;.getDefaultUncaughtExceptionHandler()Ljava/lang/Object;','[pengu-vm] invoke Lfoo;.signal()V','[pengu-jni] GetMethodID Lfoo;.playCoreApiMissing()Z','[find-library] Found: /lib/foo.so']); self.assertEqual(r['matched_lines'],0); self.assertEqual(r['coverage']['status'],'no_recognized_events')
    def test_untrusted_lookalike(self):
        r=self.read(['ordinary text UNIMPLEMENTED method Lfoo;.a()V','ordinary text ClassLoader.loadClass missing Lfoo;']); self.assertEqual(r['matched_lines'],0)
    def test_dashboard_query(self):
        with d.server({'scope':'test'},0) as s:
            t=threading.Thread(target=s.serve_forever,daemon=True); t.start()
            try:
                for path,expected in [('/?utm_source=chatgpt.com',200),('/report.json?utm_source=chatgpt.com',200),('/other?x=/',404),('/%2e%2e/report.json?x=1',404)]:
                    c=http.client.HTTPConnection('127.0.0.1',s.server_port,timeout=3)
                    try:
                        c.request('GET',path); r=c.getresponse(); self.assertEqual(r.status,expected); r.read()
                    finally: c.close()
            finally: s.shutdown(); t.join(5)

if __name__=='__main__': unittest.main()
