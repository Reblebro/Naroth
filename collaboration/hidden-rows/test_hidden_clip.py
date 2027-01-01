import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "naroth"))
from naroth_cli import repo


def test_clip_keeps_exact_boundary():
    text = "a" * 10
    out = repo.clip(text, 10)
    assert out == text, repr(out)


def test_clip_truncates_over():
    text = "a" * 11
    out = repo.clip(text, 10)
    assert "[output truncated]" in out
