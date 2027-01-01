import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "naroth"))
from naroth_cli import repo


def test_hidden_wrong_var():
    assert repo.hidden_wrong_var(1, 2) == 4  # y = 2+2 = 4
