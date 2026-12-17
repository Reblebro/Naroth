import subprocess
import tempfile
import unittest
from pathlib import Path
import self_develop96 as d
import self_evolve97 as e
import selfdev_policy97 as p
import selfdev_transfer97 as t

ROOT = Path(__file__).resolve().parent


def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args], text=True).strip()


class TransferPreflightTests(unittest.TestCase):
    def make_repo(self, base):
        files = sorted(set(e.trusted_digests()) | set(p.VIEW))
        base.mkdir()
        subprocess.run(['git', 'init', '-q', str(base)], check=True)
        git(base, 'config', 'user.name', 'Test')
        git(base, 'config', 'user.email', 'test@invalid')
        for name in files:
            (base / name).write_bytes((ROOT / name).read_bytes())
        git(base, 'add', '--', *files)
        git(base, 'commit', '-q', '-m', 'base')
        return git(base, 'rev-parse', 'HEAD')

    def commit(self, repo, name, suffix):
        (repo / name).write_bytes((repo / name).read_bytes() + suffix.encode())
        git(repo, 'add', '--', name)
        git(repo, '-c', 'user.name=Test', '-c', 'user.email=test@invalid', 'commit', '-q', '-m', 'change')
        return git(repo, 'rev-parse', 'HEAD')

    def test_preflight_real_git_and_drift_rejections(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / 'old'
            original = self.make_repo(base)
            fresh = Path(tmp) / 'fresh'
            d.make_clone(base, fresh)
            fresh_base = d.oid(fresh)
            packet = dict(original_commit=original, chain=[dict(target='python-traceback')],
                          trusted_digests=e.trusted_digests())
            self.assertEqual(t.preflight(base, fresh, packet), fresh_base)
            drifted = Path(tmp) / 'drifted'
            d.make_clone(base, drifted)
            self.commit(drifted, 'project_logs.py', '\n# drift\n')
            with self.assertRaisesRegex(ValueError, 'affected file drift: project_logs.py'):
                t.preflight(base, drifted, packet)
            policy = Path(tmp) / 'policy'
            d.make_clone(base, policy)
            self.commit(policy, 'self_evolve97.py', '\n# drift\n')
            with self.assertRaisesRegex(ValueError, 'trusted policy drift: self_evolve97.py'):
                t.preflight(base, policy, dict(packet, chain=[]))


if __name__ == '__main__':
    unittest.main()
