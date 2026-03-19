"""Tests for implication constraint arbitrage strategy.

Mathematical background (arXiv:2508.03474):
    If A logically implies B (A->B), then P(A=YES) <= P(B=YES) must hold.
    Violation creates guaranteed arbitrage:
        Buy NO on A  +  Buy YES on B
        Cost:  (1 - P(A)) + P(B)  =  1 - edge
        Payout: $1 in all valid outcomes
        Profit: edge = P(A=YES) - P(B=YES)
"""
import pytest
from datetime import datetime, timezone
from arb_scanner.scanner import ArbScanner, _estimate_exec_prob
from decision.kelly import kelly_size_arb
from models import PolymarketSnapshot


ARB_CONFIG = {
    "polymarket_fee_rate": 0.02,
    "kalshi_fee_rate": 0.015,
    "manifold_fee_rate": 0.00,
}


def make_snap(market_id: str, yes_price: float, volume_24h: float = 5000.0) -> PolymarketSnapshot:
    return PolymarketSnapshot(
        market_id=market_id,
        question=f"Q for {market_id}?",
        yes_bid=yes_price - 0.01,
        yes_ask=yes_price + 0.01,
        no_bid=1.0 - yes_price - 0.01,
        no_ask=1.0 - yes_price + 0.01,
        yes_price=yes_price,
        no_price=1.0 - yes_price,
        volume_24h=volume_24h,
        timestamp=datetime.now(timezone.utc),
    )


# ---------------------------------------------------------------------------
# scan_implication_markets
# ---------------------------------------------------------------------------

class TestScanImplicationMarkets:
    def setup_method(self):
        self.scanner = ArbScanner(arb_config=ARB_CONFIG)
        self.implications = [
            {"antecedent": "market-A", "consequent": "market-B",
             "description": "A implies B"}
        ]

    def test_fires_when_antecedent_exceeds_consequent_by_more_than_min_edge(self):
        # P(A=YES)=0.70, P(B=YES)=0.50 → edge=0.20 > 0.05 → should fire
        snaps = {
            "market-A": make_snap("market-A", 0.70),
            "market-B": make_snap("market-B", 0.50),
        }
        opps = self.scanner.scan_implication_markets(snaps, self.implications)
        assert len(opps) == 1

    def test_opportunity_targets_consequent_market_yes_side(self):
        # B is the underpriced leg — we buy YES on B
        snaps = {
            "market-A": make_snap("market-A", 0.70),
            "market-B": make_snap("market-B", 0.50),
        }
        opps = self.scanner.scan_implication_markets(snaps, self.implications)
        opp = opps[0]
        assert opp.market_id == "market-B"
        assert opp.side == "YES"
        assert opp.type == "arb"

    def test_edge_is_difference_between_antecedent_and_consequent_prices(self):
        snaps = {
            "market-A": make_snap("market-A", 0.70),
            "market-B": make_snap("market-B", 0.50),
        }
        opps = self.scanner.scan_implication_markets(snaps, self.implications)
        assert abs(opps[0].edge - 0.20) < 1e-9

    def test_fair_value_equals_antecedent_yes_price(self):
        # fair_value is the implied lower bound: B must be worth at least P(A)
        snaps = {
            "market-A": make_snap("market-A", 0.70),
            "market-B": make_snap("market-B", 0.50),
        }
        opps = self.scanner.scan_implication_markets(snaps, self.implications)
        assert abs(opps[0].fair_value - 0.70) < 1e-9

    def test_does_not_fire_when_constraint_satisfied(self):
        # P(A=YES)=0.45 <= P(B=YES)=0.60 — no violation
        snaps = {
            "market-A": make_snap("market-A", 0.45),
            "market-B": make_snap("market-B", 0.60),
        }
        opps = self.scanner.scan_implication_markets(snaps, self.implications)
        assert opps == []

    def test_does_not_fire_when_edge_below_min_threshold(self):
        # P(A)=0.54, P(B)=0.50 → edge=0.04 < min_abs_edge=0.05
        snaps = {
            "market-A": make_snap("market-A", 0.54),
            "market-B": make_snap("market-B", 0.50),
        }
        opps = self.scanner.scan_implication_markets(snaps, self.implications)
        assert opps == []

    def test_fires_exactly_at_min_edge_boundary(self):
        # edge = 0.06 > 0.05 → fires; edge = 0.04 < 0.05 → silent
        snaps_over = {
            "market-A": make_snap("market-A", 0.56),
            "market-B": make_snap("market-B", 0.50),
        }
        snaps_under = {
            "market-A": make_snap("market-A", 0.54),
            "market-B": make_snap("market-B", 0.50),
        }
        assert len(self.scanner.scan_implication_markets(snaps_over, self.implications)) == 1
        assert len(self.scanner.scan_implication_markets(snaps_under, self.implications)) == 0

    def test_returns_empty_when_antecedent_snapshot_missing(self):
        snaps = {"market-B": make_snap("market-B", 0.50)}
        opps = self.scanner.scan_implication_markets(snaps, self.implications)
        assert opps == []

    def test_returns_empty_when_consequent_snapshot_missing(self):
        snaps = {"market-A": make_snap("market-A", 0.70)}
        opps = self.scanner.scan_implication_markets(snaps, self.implications)
        assert opps == []

    def test_returns_empty_when_implications_list_is_empty(self):
        snaps = {
            "market-A": make_snap("market-A", 0.70),
            "market-B": make_snap("market-B", 0.50),
        }
        opps = self.scanner.scan_implication_markets(snaps, [])
        assert opps == []

    def test_source_tag_encodes_implication_relationship(self):
        snaps = {
            "market-A": make_snap("market-A", 0.70),
            "market-B": make_snap("market-B", 0.50),
        }
        opps = self.scanner.scan_implication_markets(snaps, self.implications)
        assert any("implication_arb:market-A" in s for s in opps[0].sources)

    def test_execution_prob_is_set_on_opportunity(self):
        snaps = {
            "market-A": make_snap("market-A", 0.70),
            "market-B": make_snap("market-B", 0.50),
        }
        opps = self.scanner.scan_implication_markets(snaps, self.implications)
        assert opps[0].execution_prob is not None
        assert 0.0 < opps[0].execution_prob <= 1.0

    def test_execution_prob_lower_for_thin_markets(self):
        snaps_thin = {
            "market-A": make_snap("market-A", 0.70, volume_24h=200.0),
            "market-B": make_snap("market-B", 0.50, volume_24h=200.0),
        }
        snaps_deep = {
            "market-A": make_snap("market-A", 0.70, volume_24h=20_000.0),
            "market-B": make_snap("market-B", 0.50, volume_24h=20_000.0),
        }
        thin_prob = self.scanner.scan_implication_markets(snaps_thin, self.implications)[0].execution_prob
        deep_prob = self.scanner.scan_implication_markets(snaps_deep, self.implications)[0].execution_prob
        assert thin_prob < deep_prob

    def test_multiple_implication_pairs_scanned_independently(self):
        implications = [
            {"antecedent": "A1", "consequent": "B1"},
            {"antecedent": "A2", "consequent": "B2"},
        ]
        snaps = {
            "A1": make_snap("A1", 0.70),
            "B1": make_snap("B1", 0.50),  # violation
            "A2": make_snap("A2", 0.40),
            "B2": make_snap("B2", 0.60),  # no violation
        }
        opps = self.scanner.scan_implication_markets(snaps, implications)
        assert len(opps) == 1
        assert opps[0].market_id == "B1"


# ---------------------------------------------------------------------------
# _estimate_exec_prob helper
# ---------------------------------------------------------------------------

class TestEstimateExecProb:
    def test_low_volume_gives_low_prob(self):
        assert _estimate_exec_prob(0.0) == pytest.approx(0.50)

    def test_high_volume_gives_high_prob(self):
        assert _estimate_exec_prob(100_000.0) == pytest.approx(0.90)

    def test_monotonically_increasing_with_volume(self):
        probs = [_estimate_exec_prob(v) for v in [0, 1000, 5000, 10000, 50000]]
        assert probs == sorted(probs)

    def test_clamped_between_0_50_and_0_90(self):
        for v in [0, 500, 5000, 50_000]:
            p = _estimate_exec_prob(v)
            assert 0.50 <= p <= 0.90


# ---------------------------------------------------------------------------
# kelly_size_arb
# ---------------------------------------------------------------------------

class TestKellySizeArb:
    def test_returns_zero_for_zero_edge(self):
        fraction, size = kelly_size_arb(
            edge=0.0, execution_prob=0.80,
            bankroll=1000.0, max_fraction=0.25, max_position=200.0,
        )
        assert fraction == 0.0
        assert size == 0.0

    def test_returns_zero_for_zero_execution_prob(self):
        fraction, size = kelly_size_arb(
            edge=0.10, execution_prob=0.0,
            bankroll=1000.0, max_fraction=0.25, max_position=200.0,
        )
        assert fraction == 0.0
        assert size == 0.0

    def test_returns_zero_for_negative_edge(self):
        fraction, size = kelly_size_arb(
            edge=-0.05, execution_prob=0.80,
            bankroll=1000.0, max_fraction=0.25, max_position=200.0,
        )
        assert fraction == 0.0
        assert size == 0.0

    def test_positive_size_for_valid_inputs(self):
        # edge + exec_prob must exceed 1.0 for Kelly to be positive:
        # breakeven is b*p == q, i.e. (e/(1-e))*p == (1-p), i.e. e+p == 1.
        # Use exec_prob=0.90 so 0.15+0.90 > 1.0.
        fraction, size = kelly_size_arb(
            edge=0.15, execution_prob=0.90,
            bankroll=1000.0, max_fraction=0.25, max_position=200.0,
        )
        assert fraction > 0.0
        assert size > 0.0

    def test_fraction_capped_at_max_fraction(self):
        # Very large edge should be capped
        fraction, _ = kelly_size_arb(
            edge=0.50, execution_prob=0.99,
            bankroll=1000.0, max_fraction=0.10, max_position=500.0,
        )
        assert fraction <= 0.10

    def test_size_capped_at_max_position(self):
        _, size = kelly_size_arb(
            edge=0.50, execution_prob=0.99,
            bankroll=100_000.0, max_fraction=0.25, max_position=50.0,
        )
        assert size <= 50.0

    def test_lower_exec_prob_produces_smaller_size(self):
        _, size_high = kelly_size_arb(
            edge=0.10, execution_prob=0.90,
            bankroll=1000.0, max_fraction=0.25, max_position=200.0,
        )
        _, size_low = kelly_size_arb(
            edge=0.10, execution_prob=0.55,
            bankroll=1000.0, max_fraction=0.25, max_position=200.0,
        )
        assert size_high > size_low

    def test_worked_example(self):
        # edge=0.20, exec_prob=0.80, bankroll=1000, max_fraction=0.25, max_position=200
        # b = 0.20 / 0.80 = 0.25
        # raw_kelly = ((0.25*0.80 - 0.20) / 0.25) * sqrt(0.80)
        #           = ((0.20 - 0.20) / 0.25) * 0.894 = 0.0
        # Edge right at the breakeven — should return 0
        fraction, size = kelly_size_arb(
            edge=0.20, execution_prob=0.80,
            bankroll=1000.0, max_fraction=0.25, max_position=200.0,
        )
        assert fraction == pytest.approx(0.0, abs=1e-9)
        assert size == pytest.approx(0.0, abs=1e-9)

    def test_worked_example_profitable(self):
        # edge=0.15, exec_prob=0.90
        # b = 0.15 / 0.85 ≈ 0.1765
        # raw_kelly = ((0.1765*0.90 - 0.10) / 0.1765) * sqrt(0.90)
        #           = ((0.1588 - 0.10) / 0.1765) * 0.9487
        #           = (0.0588 / 0.1765) * 0.9487 ≈ 0.3333 * 0.9487 ≈ 0.3162
        # capped at max_fraction=0.25 → fraction=0.25 → size=250 → capped to 200
        fraction, size = kelly_size_arb(
            edge=0.15, execution_prob=0.90,
            bankroll=1000.0, max_fraction=0.25, max_position=200.0,
        )
        assert fraction == pytest.approx(0.25)
        assert size == pytest.approx(200.0)
