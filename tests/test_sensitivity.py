from sensitivity import describe


def test_small_differences_are_never_shown():
    assert describe(66, 66) == "no change"
    assert describe(66, 69) == "changes by fewer than 10 patients"
    assert describe(66, 101) == "about 100 patients"
    assert describe(66, 4) == "hidden (small group)"
