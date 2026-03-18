import pytest
from datetime import datetime, timezone
from arb_scanner.scanner import ArbScanner
from models import PolymarketSnapshot, SourceProbability, Opportunity


def snap(yes_price: float) -> PolymarketSnapshot:
    return PolymarketSnapshot(
        market_id="m1", question="Q?",
        yes_bid=yes_price - 0.01, yes_ask=yes_price + 0.01,
        no_bid=1 - yes_price - 0.01, no_ask=1 - yes_price + 0.01,
        yes_price=yes_price, no_price=1.0 - yes_price,
        volume_24h=10000.0, timestamp=datetime.now(timezone.utc),
    )


ARB_CONFIG = {
    "polymarket_fee_rate": 0.02,
    "kalshi_fee_rate": 0.015,
    "manifold_fee_rate": 0.00,
}


def test_cross_market_arb_fires_above_threshold():
    scanner = ArbScanner(arb_config=ARB_CONFIG)
    polymarket_snap = snap(0.40)
    external = SourceProbability("m1", "kalshi", 0.50, datetime.now(timezone.utc))
    # fee_threshold = 0.02 + 0.015 = 0.035; diff = 0.10 > 0.035
    opps = scanner.scan_cross_market(polymarket_snap, [external])
    assert len(opps) == 1
    assert opps[0].type == "arb"
    assert opps[0].side == "YES"


def test_cross_market_arb_does_not_fire_below_threshold():
    scanner = ArbScanner(arb_config=ARB_CONFIG)
    polymarket_snap = snap(0.40)
    external = SourceProbability("m1", "kalshi", 0.42, datetime.now(timezone.utc))
    # diff = 0.02 < fee_threshold (0.035)
    opps = scanner.scan_cross_market(polymarket_snap, [external])
    assert len(opps) == 0


def test_manifold_arb_uses_zero_fee():
    scanner = ArbScanner(arb_config=ARB_CONFIG)
    polymarket_snap = snap(0.40)
    external = SourceProbability("m1", "manifold", 0.43, datetime.now(timezone.utc))
    # fee_threshold = 0.02 + 0.00 = 0.02; diff = 0.03 > 0.02
    opps = scanner.scan_cross_market(polymarket_snap, [external])
    assert len(opps) == 1


def test_related_market_arb_detects_sum_violation():
    scanner = ArbScanner(arb_config=ARB_CONFIG)
    snaps = [snap(0.60), snap(0.55)]  # sum = 1.15, violates ~1.0
    opps = scanner.scan_related_markets(snaps, group_id="election")
    assert len(opps) > 0


def test_related_market_arb_no_fire_when_sum_valid():
    scanner = ArbScanner(arb_config=ARB_CONFIG)
    snaps = [snap(0.50), snap(0.48)]  # sum ~= 0.98, within tolerance
    opps = scanner.scan_related_markets(snaps, group_id="election")
    assert len(opps) == 0


def test_related_market_arb_detects_underpriced_sum():
    scanner = ArbScanner(arb_config=ARB_CONFIG)
    snaps = [snap(0.35), snap(0.30)]  # sum = 0.65, underpriced
    opps = scanner.scan_related_markets(snaps, group_id="election")
    assert len(opps) > 0
    assert opps[0].side == "YES"
