import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "naroth"))
import rows_repo


def test_hidden_t_index():
    assert rows_repo.hidden_t_index([10, 20, 30]) == 20
