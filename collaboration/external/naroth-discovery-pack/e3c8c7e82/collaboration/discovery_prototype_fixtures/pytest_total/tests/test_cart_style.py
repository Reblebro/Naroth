from shop.cart import line_total


def test_line_total_for_pair():
    assert line_total(3, 4) == 12


def test_line_total_for_two_twos():
    assert line_total(2, 2) == 4


def test_line_total_for_zero():
    assert line_total(0, 0) == 0
