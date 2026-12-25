from mathutil.ops import add


def test_add_positive():
    assert add(2, 3) == 5


def test_add_zero():
    assert add(0, 4) == 4
