import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "naroth"))
from naroth_cli import repo


def test_hidden_arg_order():
    # helper should be (y, x) but called (x, y); fix arg order
    assert repo.hidden_arg_order(2, 5) == 3  # helper(5,2)=5-2=3
