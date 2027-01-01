import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "naroth"))
from naroth_cli import repo


def test_hidden_missing_return():
    assert repo.hidden_missing_return(True, 5) == 6
    assert repo.hidden_missing_return(False, 5) == 6
