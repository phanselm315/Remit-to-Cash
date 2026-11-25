from evalkit.provenance import check_cite, value_in_span


def test_money_and_dates_normalize():
    assert value_in_span("1234.50", "Total $1,234.50")
    assert value_in_span("-85.00", "Amount 85.00")
    assert not value_in_span("1234.50", "Total $1,234.55")
    assert value_in_span("2026-11-03", "Check date: 11/03/2026")
    assert value_in_span("2026-11-03", "Nov 03, 2026")
    assert not value_in_span("2026-11-03", "11/04/2026")


def test_cite_bounds():
    texts = ["abc 12.00 def"]
    assert check_cite(texts, 1, (4, 9), "12.00")[0]
    assert not check_cite(texts, 1, (0, 3), "12.00")[0]
    assert not check_cite(texts, 2, (0, 3), "12.00")[0]
    assert not check_cite(texts, 1, (5, 99), "12.00")[0]
