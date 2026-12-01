import subprocess
import tempfile
import unittest
from pathlib import Path
from perpetuity import convergence_approval as a

class ApprovalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.p = Path(self.temp.name)
        subprocess.run(['/usr/bin/openssl','genpkey','-algorithm','ED25519','-out',str(self.p/'key')],check=True)
        self.pub = subprocess.check_output(['/usr/bin/openssl','pkey','-in',str(self.p/'key'),'-pubout'])
        self.authority = a.digest(self.pub)
        self.record = a.review('a'*40,'b'*40,'c'*40,b'manifest',b'bundle','d'*64,
                               b'dependencies',b'migration',b'verdict',402,'e'*64,self.authority)
        self.raw = a.canonical(a.decision(self.record,'approved',100,200))
        self.sig = self.sign(self.raw)
    def sign(self, raw):
        (self.p/'message').write_bytes(raw)
        return subprocess.check_output(['/usr/bin/openssl','pkeyutl','-sign','-rawin',
                                        '-inkey',str(self.p/'key'),'-in',str(self.p/'message')])
    def check(self, **changes):
        args = dict(record=self.record,signed=self.raw,signature=self.sig,public_key=self.pub,
                    expected_authority=self.authority,expected_target='e'*64,active_parent='a'*40,
                    active_sequence=401,now=150,revoked_decisions=set(),revoked_keys=set())
        return a.verify_decision(**(args|changes))
    def test_approval(self):
        self.assertEqual(self.check()['state'],'approved')
        self.assertFalse(self.check()['production_authorized'])
    def test_lifecycle(self):
        rejected=a.canonical(a.decision(self.record,'rejected',100,200))
        for changes,state in [({'signed':rejected,'signature':self.sign(rejected)},'rejected'),
                              ({'now':200},'expired'),({'now':99},'not_yet_valid'),
                              ({'active_parent':'f'*40},'stale'),({'active_sequence':402},'stale'),
                              ({'revoked_decisions':{a.digest(self.raw)}},'revoked')]:
            with self.subTest(state=state):
                self.assertEqual(self.check(**changes)['state'],state)
    def test_identity_mutations(self):
        for field in ('manifest_sha256','bundle_sha256','model_sha256','dependencies_sha256',
                      'migration_sha256','verdict_sha256','tree','commit','parent'):
            with self.subTest(field=field),self.assertRaises(ValueError):
                self.check(record=self.record|{field:'f'*len(self.record[field])})
    def test_wrong_authority_target_and_signature(self):
        for changes in ({'expected_authority':'f'*64},{'expected_target':'f'*64},
                        {'revoked_keys':{self.authority}},{'signature':b'\0'*64},
                        {'signed':self.raw+b' '},{'record':self.record|{'channel':'production'}},
                        {'record':self.record|{'production_authorized':True}}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                self.check(**changes)
    def test_deterministic_review(self):
        self.assertEqual(self.record,a.review('a'*40,'b'*40,'c'*40,b'manifest',b'bundle','d'*64,
                        b'dependencies',b'migration',b'verdict',402,'e'*64,self.authority))
        self.assertNotEqual(self.record['bundle_sha256'],a.digest(b'bundl'))
    def test_invalid_window(self):
        for start,end in ((100,100),(100,86501),(True,200)):
            with self.assertRaises(ValueError):
                a.decision(self.record,'approved',start,end)

if __name__=='__main__':
    unittest.main()
