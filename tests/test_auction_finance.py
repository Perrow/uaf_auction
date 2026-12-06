import pytest

from auction_finance import calculate_seller_settlement


@pytest.mark.parametrize(
    ("sales", "rate", "fee", "expected"),
    [
        (60, 0.20, 10, (12, 10, 38)),
        (60, 0.20, 100, (12, 48, 0)),
        (0, 0.20, 100, (0, 0, 0)),
        (15, 0.10, 0.50, (2, 0.50, 12)),
    ],
)
def test_calculate_seller_settlement(sales, rate, fee, expected):
    assert calculate_seller_settlement(sales, rate, fee) == expected
