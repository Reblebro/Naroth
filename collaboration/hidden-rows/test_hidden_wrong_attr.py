import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "naroth"))
from naroth_cli import repo


class _Obj:
    def __init__(self):
        self.foo = "wrong"
        self.bar = "right"


def test_hidden_wrong_attr():
    assert repo.hidden_wrong_attr(_Obj()) == "right"
