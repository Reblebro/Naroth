import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "naroth"))
from naroth_cli import repo


def test_path_matches_exact_prefix_boundary():
    assert repo.path_matches("foobar", "foo") is False
    assert repo.path_matches("foo/bar", "foo") is True
    assert repo.path_matches("foo", "foo") is True
