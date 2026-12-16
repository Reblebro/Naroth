import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
import speed_benchmark11 as b


class ArchiveExtractionTests(unittest.TestCase):
    def assert_refused(self, archive, pattern):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / 'work'
            work.mkdir()

            class Fixed:
                def __init__(self, *a, **k):
                    pass

                def __enter__(self):
                    return str(work)

                def __exit__(self, *a):
                    return False

            with patch.object(b.tempfile, 'TemporaryDirectory', Fixed):
                with self.assertRaisesRegex(ValueError, pattern):
                    b.storage(Path(__file__).resolve().parent, archive)
            scale = work / 'scale'
            self.assertEqual(list(scale.rglob('*')) if scale.exists() else [], [])
            self.assertFalse((Path(tmp) / 'escaped.txt').exists())

    def test_rejects_parent_path_member(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / 'bad.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('../escaped.txt', 'outside')
            self.assert_refused(archive, 'unsafe archive path')

    def test_rejects_oversized_member(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / 'bomb.zip'
            with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as z:
                z.writestr('huge.bin', b'0' * (9 * 1024 * 1024))
            self.assert_refused(archive, 'archive member too large')


if __name__ == '__main__':
    unittest.main()
