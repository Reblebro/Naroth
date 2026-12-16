import base64
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import release_updater as u


def archive():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('example.txt', 'review only')
    return buf.getvalue()


def release(raw):
    return {'draft': False, 'prerelease': False, 'tag_name': 'v0.57', 'assets': [
        {'name': 'Seth-Native-v0.57.zip', 'id': 42, 'size': len(raw),
         'digest': 'sha256:' + hashlib.sha256(raw).hexdigest()}]}


def envelope():
    data = {'format': 'seth-update-v1', 'version': 'v0.57', 'commit': 'a'*40}
    return {'encoding': 'base64', 'type': 'file', 'content': base64.b64encode(json.dumps(data).encode()).decode()}


class UpdateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.raw = archive()

    def test_canonical_repository(self):
        self.assertEqual(u.REPO, 'repos/Reblebro/Naroth')
        self.assertEqual(u.CHANNEL, u.REPO + '/contents/collaboration/update-channel.json?ref=main')
        with patch.object(u, 'gh_json', side_effect=[envelope(), release(self.raw)]) as gh, \
             patch.object(u.subprocess, 'run', side_effect=self.fake_transfer):
            self.assertEqual(u.poll(self.root, 56), 0)
        self.assertEqual(gh.call_args_list[0].args[0], u.CHANNEL)
        self.assertEqual(gh.call_args_list[1].args[0], u.REPO + '/releases/latest')

    def test_version(self):
        self.assertGreater(u.version('v0.100'), u.version('v0.99'))
        for v in ('v0.057', 'v0.57-beta', '../v0.57', 'v1.0'):
            with self.assertRaises(ValueError):
                u.version(v)

    def test_reject_channel(self):
        for c in ('main', '../secret', 'a'*39):
            with self.assertRaises(ValueError):
                u.channel({'format': 'seth-update-v1', 'version': 'v0.57', 'commit': c})

    def test_asset_policy(self):
        a = release(self.raw)
        self.assertEqual(u.asset(a, 57)['id'], 42)
        self.assertIsNone(u.asset(a, 58))
        a['prerelease'] = True
        self.assertIsNone(u.asset(a, 57))
        a['prerelease'] = False
        a['assets'][0]['digest'] = None
        self.assertIsNone(u.asset(a, 57))

    def fake_transfer(self, args, **kwargs):
        kwargs['stdout'].write(self.raw)
        return subprocess.CompletedProcess(args, 0)

    def test_verified_download_and_cache(self):
        target = self.root / 'package.zip'
        sha = hashlib.sha256(self.raw).hexdigest()
        with patch.object(u.subprocess, 'run', side_effect=self.fake_transfer) as run:
            self.assertEqual(u.download('fixed', target, sha, len(self.raw)), 'downloaded')
            self.assertEqual(u.download('fixed', target, sha, len(self.raw)), 'already verified')
            self.assertEqual(run.call_count, 1)
        self.assertEqual(target.read_bytes(), self.raw)

    def test_failed_digest_preserves_previous(self):
        target = self.root / 'package.zip'
        target.write_bytes(b'previous')
        with patch.object(u.subprocess, 'run', side_effect=self.fake_transfer):
            with self.assertRaises(ValueError):
                u.download('fixed', target, '0'*64, len(self.raw))
        self.assertEqual(target.read_bytes(), b'previous')
        self.assertEqual(list(self.root.glob('.download-*')), [])

    def test_source_fallback(self):
        def stage(commit, target):
            self.assertEqual(commit, 'a'*40)
            target.write_bytes(self.raw)
            return 'downloaded via Git'
        with patch.object(u, 'gh_json', side_effect=[envelope(), subprocess.CalledProcessError(1, 'gh')]), patch.object(u, 'stage_source', side_effect=stage):
            self.assertEqual(u.poll(self.root, 56), 0)
        status = json.loads((self.root / 'status.json').read_text())
        self.assertEqual(status['state'], 'source staged')
        self.assertFalse(status['activated'])
        self.assertTrue((self.root / status['file']).is_file())

    def test_source_reject_wrong_commit(self):
        target = self.root / 'source.zip'
        with patch.object(u.subprocess, 'run') as run:
            run.side_effect = [subprocess.CompletedProcess([], 0),
                               subprocess.CompletedProcess([], 0),
                               subprocess.CompletedProcess([], 0, stdout='b'*40)]
            with self.assertRaisesRegex(ValueError, 'commit mismatch'):
                u.stage_source('a'*40, target)
        self.assertFalse(target.exists())

    def test_source_cache_without_receipt_refetches(self):
        target = self.root / 'source.zip'
        target.write_bytes(self.raw)
        with patch.object(u.subprocess, 'run') as run:
            run.side_effect = subprocess.CalledProcessError(1, 'git')
            with self.assertRaises(subprocess.CalledProcessError):
                u.stage_source('a'*40, target)
            self.assertEqual(run.call_count, 1)

    def test_source_cache_receipt_matches(self):
        target = self.root / 'source.zip'
        target.write_bytes(self.raw)
        receipt = target.with_name(target.name + '.verified.json')
        u.atomic_json(receipt, {'commit': 'a'*40, 'size': len(self.raw),
                                'sha256': hashlib.sha256(self.raw).hexdigest()})
        with patch.object(u.subprocess, 'run') as run:
            self.assertEqual(u.stage_source('a'*40, target), 'already staged')
            run.assert_not_called()

    def test_source_cache_corruption_refetches(self):
        target = self.root / 'source.zip'
        target.write_bytes(self.raw)
        receipt = target.with_name(target.name + '.verified.json')
        u.atomic_json(receipt, {'commit': 'a'*40, 'size': len(self.raw),
                                'sha256': '0'*64})
        with patch.object(u.subprocess, 'run') as run:
            run.side_effect = subprocess.CalledProcessError(1, 'git')
            with self.assertRaises(subprocess.CalledProcessError):
                u.stage_source('a'*40, target)
            run.assert_called_once()

    def test_source_cache_wrong_commit_refetches(self):
        target = self.root / 'source.zip'
        target.write_bytes(self.raw)
        u.atomic_json(target.with_name(target.name + '.verified.json'),
                      {'commit': 'b'*40, 'size': len(self.raw),
                       'sha256': hashlib.sha256(self.raw).hexdigest()})
        with patch.object(u.subprocess, 'run') as run:
            run.side_effect = subprocess.CalledProcessError(1, 'git')
            with self.assertRaises(subprocess.CalledProcessError):
                u.stage_source('a'*40, target)
            run.assert_called_once()

    def test_source_cache_receipt_symlink_rejected(self):
        target = self.root / 'source.zip'
        target.with_name(target.name + '.verified.json').symlink_to(self.root / 'other')
        with self.assertRaisesRegex(ValueError, 'receipt symlink'):
            u.stage_source('a'*40, target)

    def test_source_cache_receipt_written_after_fetch(self):
        target = self.root / 'source.zip'
        def fake_git(args, **kwargs):
            if 'rev-parse' in args:
                return subprocess.CompletedProcess(args, 0, stdout='a'*40)
            if 'archive' in args:
                kwargs['stdout'].write(self.raw)
            return subprocess.CompletedProcess(args, 0)
        with patch.object(u.subprocess, 'run', side_effect=fake_git) as run:
            self.assertEqual(u.stage_source('a'*40, target), 'downloaded via Git')
            self.assertEqual(run.call_count, 4)
            self.assertEqual(u.stage_source('a'*40, target), 'already staged')
            self.assertEqual(run.call_count, 4)
        receipt = json.loads(target.with_name(target.name + '.verified.json').read_text())
        self.assertEqual(receipt, {'commit': 'a'*40, 'size': len(self.raw),
                                   'sha256': hashlib.sha256(self.raw).hexdigest()})
        self.assertEqual(target.stat().st_mode & 0o077, 0)
        self.assertEqual(target.with_name(target.name + '.verified.json').stat().st_mode & 0o077, 0)

    def test_source_reject_bad_id(self):
        with self.assertRaises(ValueError):
            u.stage_source('main', self.root / 'source.zip')

    def test_package_poll(self):
        with patch.object(u, 'gh_json', side_effect=[envelope(), release(self.raw)]), patch.object(u.subprocess, 'run', side_effect=self.fake_transfer):
            self.assertEqual(u.poll(self.root, 56), 0)
        self.assertEqual(json.loads((self.root / 'status.json').read_text())['state'], 'package staged')

    def test_unannounced_release_version_not_staged(self):
        newer = release(self.raw)
        newer['tag_name'] = 'v0.99'
        newer['assets'][0].update(name='Seth-Native-v0.99.zip', id=99)
        staged = []
        def source(commit, target):
            staged.append(commit); target.write_bytes(self.raw); return 'downloaded via Git'
        with patch.object(u, 'gh_json', side_effect=[envelope(), newer]), \
             patch.object(u, 'stage_source', side_effect=source), \
             patch.object(u.subprocess, 'run', side_effect=self.fake_transfer) as run:
            self.assertEqual(u.poll(self.root, 56), 0)
        status = json.loads((self.root / 'status.json').read_text())
        self.assertEqual(status['state'], 'source staged')
        self.assertEqual(status['version'], 'v0.57')
        self.assertEqual(staged, ['a'*40])
        self.assertFalse((self.root / 'Seth-Native-v0.99.zip').exists())
        run.assert_not_called()

    def test_reject_unsafe_api_endpoint(self):
        bad = ('-', '--hostname', '-H', '', 'fixed\n--hostname', 'a b',
               '/repos/x', 'repos//x', 'repos/../user', 'repos/./x')
        with patch.object(u.subprocess, 'run') as run:
            for endpoint in bad:
                with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                    u.gh_json(endpoint)
            run.assert_not_called()
        target = self.root / 'package.zip'
        sha = hashlib.sha256(self.raw).hexdigest()
        with patch.object(u.subprocess, 'run') as run:
            for endpoint in ('--hostname', '-H', 'fixed\n'):
                with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                    u.download(endpoint, target, sha, len(self.raw))
            run.assert_not_called()
        self.assertFalse(target.exists())
        self.assertEqual(list(self.root.glob('.download-*')), [])

    def test_source_git_fetch_restricts_redirects_and_tls(self):
        target = self.root / 'source.zip'
        def fake_git(args, **kwargs):
            if 'rev-parse' in args:
                return subprocess.CompletedProcess(args, 0, stdout='a'*40)
            if 'archive' in args:
                kwargs['stdout'].write(self.raw)
            return subprocess.CompletedProcess(args, 0)
        with patch.object(u.subprocess, 'run', side_effect=fake_git) as run:
            self.assertEqual(u.stage_source('a'*40, target), 'downloaded via Git')
            for call in run.call_args_list:
                args = call.args[0]
                self.assertIn('http.followRedirects=false', args)
                self.assertIn('http.sslVerify=true', args)
                self.assertEqual(call.kwargs['env'].get('GIT_ALLOW_PROTOCOL'), 'https')

    def test_download_requires_digest_and_size(self):
        target = self.root / 'package.zip'
        sha = hashlib.sha256(self.raw).hexdigest()
        with patch.object(u.subprocess, 'run', side_effect=self.fake_transfer) as run:
            for args in (('fixed', target), ('fixed', target, sha),
                         ('fixed', target, sha, None), ('fixed', target, sha, True),
                         ('fixed', target, '', len(self.raw)), ('fixed', target, '0'*63, len(self.raw))):
                with self.subTest(args=args), self.assertRaises(ValueError):
                    u.download(*args)
            run.assert_not_called()
        self.assertFalse(target.exists())

    def test_failure_status(self):
        with patch.object(u, 'gh_json', side_effect=OSError):
            self.assertEqual(u.poll(self.root, 56), 1)
        self.assertEqual(json.loads((self.root / 'status.json').read_text())['state'], 'check failed')

    def test_symlink(self):
        target = self.root / 'package.zip'
        target.symlink_to(self.root / 'secret')
        with self.assertRaises(ValueError):
            u.download('fixed', target)

    def test_update_root_must_be_private(self):
        loose = self.root / 'loose'; loose.mkdir(mode=0o755)
        with patch.object(u, 'gh_json') as gh:
            with self.assertRaises(ValueError): u.poll(loose, 56)
            gh.assert_not_called()
        link = self.root / 'linked'; link.symlink_to(loose, target_is_directory=True)
        with patch.object(u, 'gh_json') as gh:
            with self.assertRaises(ValueError): u.poll(link, 56)
            gh.assert_not_called()
        fresh = self.root / 'fresh'
        with patch.object(u, 'gh_json', side_effect=OSError):
            self.assertEqual(u.poll(fresh, 56), 1)
        self.assertEqual(fresh.stat().st_mode & 0o077, 0)
        self.assertEqual((fresh / 'status.json').stat().st_mode & 0o077, 0)


if __name__ == '__main__':
    unittest.main()
