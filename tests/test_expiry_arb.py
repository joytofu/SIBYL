"""Tests for near-expiry binary arbitrage strategy.

Strategy: buy both YES and NO when YES_ask + NO_ask < $1.00 on markets
expiring within 5 minutes. Settlement guarantees exactly $1 payout.

Example from the original specification:
    YES ask = $0.48,  NO ask = $0.49
    Total cost  = $0.97
    Payout      = $1.00
    Profit      = $0.03 per share  (zero directional risk)
"""
import pytest
from datetime import datetime, timezone, timedelta
from arb_scanner.scanner import ArbScanner
from models import PolymarketSnapshot


ARB_CONFIG = {
    "polymarket_fee_rate": 0.02,
    "kalshi_fee_rate": 0.015,
    "manifold_fee_rate": 0.00,
}


def make_snap(
    yes_ask: float,
    no_ask: float,
    minutes_to_expiry: float | None = 3.0,
    volume_24h: float = 5000.0,
    market_id: str = "mkt-1",
) -> PolymarketSnapshot:
    yes_bid = yes_ask - 0.02
    no_bid = no_ask - 0.02
    expires_at = (
        datetime.now(timezone.utc) + timedelta(minutes=minutes_to_expiry)
        if minutes_to_expiry is not None
        else None
    )
    return PolymarketSnapshot(
        market_id=market_id,
        question="Will X happen?",
        yes_bid=yes_bid,
        yes_ask=yes_ask,
        no_bid=no_bid,
        no_ask=no_ask,
        yes_price=(yes_bid + yes_ask) / 2,
        no_price=(no_bid + no_ask) / 2,
        volume_24h=volume_24h,
        timestamp=datetime.now(timezone.utc),
        expires_at=expires_at,
    )


class TestScanExpiryArb:
    def setup_method(self):
        self.scanner = ArbScanner(arb_config=ARB_CONFIG)

    # -----------------------------------------------------------------------
    # Core detection
    # -----------------------------------------------------------------------

    def test_fires_when_ask_sum_below_one_and_market_near_expiry(self):
        # YES=0.48 + NO=0.49 = 0.97 < 1.00, expires in 3 min
        snap = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=3.0)
        opps = self.scanner.scan_expiry_arb(snap)
        assert len(opps) == 1

    def test_opportunity_type_is_arb(self):
        snap = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=3.0)
        opp = self.scanner.scan_expiry_arb(snap)[0]
        assert opp.type == "arb"

    def test_opportunity_side_is_yes(self):
        snap = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=3.0)
        opp = self.scanner.scan_expiry_arb(snap)[0]
        assert opp.side == "YES"

    def test_polymarket_price_is_total_ask_cost(self):
        # polymarket_price represents the combined cost of both legs
        snap = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=3.0)
        opp = self.scanner.scan_expiry_arb(snap)[0]
        assert opp.polymarket_price == pytest.approx(0.97)

    def test_fair_value_is_one(self):
        # At settlement, exactly one side pays $1 — combined fair value is always $1
        snap = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=3.0)
        opp = self.scanner.scan_expiry_arb(snap)[0]
        assert opp.fair_value == pytest.approx(1.0)

    def test_edge_equals_one_minus_total_ask(self):
        snap = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=3.0)
        opp = self.scanner.scan_expiry_arb(snap)[0]
        assert opp.edge == pytest.approx(1.0 - 0.97)

    def test_worked_example_from_specification(self):
        # Exact numbers from the user's specification
        snap = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=3.0)
        opp = self.scanner.scan_expiry_arb(snap)[0]
        assert opp.edge == pytest.approx(0.03)
        assert opp.polymarket_price == pytest.approx(0.97)
        assert opp.fair_value == pytest.approx(1.0)

    # -----------------------------------------------------------------------
    # Time-gating
    # -----------------------------------------------------------------------

    def test_does_not_fire_when_expiry_beyond_window(self):
        # 10 minutes away — outside the default 5-minute window
        snap = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=10.0)
        opps = self.scanner.scan_expiry_arb(snap)
        assert opps == []

    def test_fires_at_exactly_the_window_boundary(self):
        # Just inside (4.9 min) fires; just outside (5.1 min) does not
        inside = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=4.9)
        outside = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=5.1)
        assert len(self.scanner.scan_expiry_arb(inside)) == 1
        assert len(self.scanner.scan_expiry_arb(outside)) == 0

    def test_does_not_fire_when_market_already_expired(self):
        snap = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=-1.0)
        opps = self.scanner.scan_expiry_arb(snap)
        assert opps == []

    def test_does_not_fire_when_expires_at_is_none(self):
        snap = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=None)
        opps = self.scanner.scan_expiry_arb(snap)
        assert opps == []

    def test_custom_window_parameter_respected(self):
        # 8-minute window should catch a market expiring in 7 minutes
        snap = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=7.0)
        opps = self.scanner.scan_expiry_arb(snap, max_minutes_to_expiry=8.0)
        assert len(opps) == 1

    # -----------------------------------------------------------------------
    # Profit threshold
    # -----------------------------------------------------------------------

    def test_does_not_fire_when_edge_below_min_profit(self):
        # YES=0.49 + NO=0.50 = 0.99, edge=0.01 < default min 0.02
        snap = make_snap(yes_ask=0.49, no_ask=0.50, minutes_to_expiry=3.0)
        opps = self.scanner.scan_expiry_arb(snap)
        assert opps == []

    def test_fires_when_edge_meets_min_profit(self):
        # YES=0.48 + NO=0.50 = 0.98, edge=0.02 == min_profit_per_dollar
        snap = make_snap(yes_ask=0.48, no_ask=0.50, minutes_to_expiry=3.0)
        opps = self.scanner.scan_expiry_arb(snap, min_profit_per_dollar=0.02)
        assert len(opps) == 1

    def test_does_not_fire_when_ask_sum_equals_one(self):
        # YES=0.50 + NO=0.50 = 1.00, no profit
        snap = make_snap(yes_ask=0.50, no_ask=0.50, minutes_to_expiry=3.0)
        opps = self.scanner.scan_expiry_arb(snap)
        assert opps == []

    def test_does_not_fire_when_ask_sum_exceeds_one(self):
        # YES=0.52 + NO=0.52 = 1.04 — would be a loss, not a profit
        snap = make_snap(yes_ask=0.52, no_ask=0.52, minutes_to_expiry=3.0)
        opps = self.scanner.scan_expiry_arb(snap)
        assert opps == []

    def test_custom_min_profit_parameter_respected(self):
        # edge=0.03 — fires with default (0.02) but not with stricter (0.05)
        snap = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=3.0)
        assert len(self.scanner.scan_expiry_arb(snap, min_profit_per_dollar=0.02)) == 1
        assert len(self.scanner.scan_expiry_arb(snap, min_profit_per_dollar=0.05)) == 0

    # -----------------------------------------------------------------------
    # Source encoding
    # -----------------------------------------------------------------------

    def test_source_encodes_both_ask_prices(self):
        snap = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=3.0)
        opp = self.scanner.scan_expiry_arb(snap)[0]
        assert any("expiry_arb" in s for s in opp.sources)
        assert any("YES@0.480" in s for s in opp.sources)
        assert any("NO@0.490" in s for s in opp.sources)

    def test_source_encodes_minutes_remaining(self):
        snap = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=3.0)
        opp = self.scanner.scan_expiry_arb(snap)[0]
        # Source should contain a time annotation
        assert any("min" in s for s in opp.sources)

    # -----------------------------------------------------------------------
    # Confidence and execution probability
    # -----------------------------------------------------------------------

    def test_confidence_is_between_0_and_1(self):
        snap = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=3.0)
        opp = self.scanner.scan_expiry_arb(snap)[0]
        assert 0.0 < opp.confidence <= 1.0

    def test_confidence_higher_closer_to_expiry(self):
        snap_close = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=1.0)
        snap_far = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=4.5)
        opp_close = self.scanner.scan_expiry_arb(snap_close)[0]
        opp_far = self.scanner.scan_expiry_arb(snap_far)[0]
        assert opp_close.confidence >= opp_far.confidence

    def test_execution_prob_is_set(self):
        snap = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=3.0)
        opp = self.scanner.scan_expiry_arb(snap)[0]
        assert opp.execution_prob is not None
        assert 0.0 < opp.execution_prob <= 1.0

    def test_execution_prob_lower_for_thin_markets(self):
        snap_thin = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=3.0,
                              volume_24h=100.0)
        snap_deep = make_snap(yes_ask=0.48, no_ask=0.49, minutes_to_expiry=3.0,
                              volume_24h=50_000.0)
        thin_prob = self.scanner.scan_expiry_arb(snap_thin)[0].execution_prob
        deep_prob = self.scanner.scan_expiry_arb(snap_deep)[0].execution_prob
        assert thin_prob < deep_prob

    # -----------------------------------------------------------------------
    # Large-edge case
    # -----------------------------------------------------------------------

    def test_large_edge_detected(self):
        # YES=0.30 + NO=0.30 = 0.60, edge=0.40 — wide spread near expiry
        snap = make_snap(yes_ask=0.30, no_ask=0.30, minutes_to_expiry=2.0)
        opps = self.scanner.scan_expiry_arb(snap)
        assert len(opps) == 1
        assert opps[0].edge == pytest.approx(0.40)
