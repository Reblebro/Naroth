import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "naroth"))
from naroth_cli import repo


def test_hidden_wrong_key():
    assert repo.hidden_wrong_key({"bar": 7, "foo": 9}) == 7
