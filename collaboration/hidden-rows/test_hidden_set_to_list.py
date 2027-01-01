import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "naroth"))
from naroth_cli import repo


def test_hidden_set_to_list():
    # should return a list, not a set
    assert repo.hidden_set_to_list(1, 2) == [1, 2]
    assert isinstance(repo.hidden_set_to_list(1, 2), list)
