from pace.speed import minutes_per_kilometer


def test_pace_for_ten_kilometers():
    assert minutes_per_kilometer(10, 50) == 5.0


def test_pace_for_single_kilometer_five():
    assert minutes_per_kilometer(1, 5) == 5.0


def test_pace_for_single_kilometer_eight():
    assert minutes_per_kilometer(1, 8) == 8.0
