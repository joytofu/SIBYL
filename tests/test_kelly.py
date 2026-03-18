import pytest
from decision.kelly import kelly_size


def test_known_example():
    # price=0.40, fair_value=0.50
    # b = 0.60/0.40 = 1.5
    # kelly = (1.5*0.50 - 0.50) / 1.5 = 0.25/1.5 = 0.1667
    fraction, size = kelly_size(
        polymarket_price=0.40,
        fair_value=0.50,
        bankroll=500.0,
        max_fraction=0.25,
        max_position=200.0,
    )
    assert fraction == pytest.approx(0.1667, abs=0.001)
    assert size == pytest.approx(500.0 * 0.1667, abs=0.5)


def test_fraction_capped_at_max():
    fraction, size = kelly_size(
        polymarket_price=0.10,
        fair_value=0.90,
        bankroll=1000.0,
        max_fraction=0.25,
        max_position=200.0,
    )
    assert fraction <= 0.25
    assert size <= 250.0


def test_position_capped_at_max_position():
    fraction, size = kelly_size(
        polymarket_price=0.40,
        fair_value=0.50,
        bankroll=10_000.0,
        max_fraction=0.25,
        max_position=200.0,
    )
    assert size <= 200.0


def test_zero_edge_returns_zero():
    fraction, size = kelly_size(
        polymarket_price=0.50,
        fair_value=0.50,
        bankroll=1000.0,
        max_fraction=0.25,
        max_position=200.0,
    )
    assert fraction == pytest.approx(0.0, abs=0.001)
    assert size == pytest.approx(0.0, abs=0.01)


def test_negative_edge_returns_zero():
    fraction, size = kelly_size(
        polymarket_price=0.60,
        fair_value=0.40,
        bankroll=1000.0,
        max_fraction=0.25,
        max_position=200.0,
    )
    assert fraction == 0.0
    assert size == 0.0
