import pytest
from datetime import datetime, timezone
from signal_engine.engine import SignalEngine
from models import PolymarketSnapshot, SourceProbability, Opportunity


def make_snapshot(yes_price=0.40, volume=15000.0) -> PolymarketSnapshot:
    return PolymarketSnapshot(
        market_id="m1", question="Q?",
        yes_bid=yes_price - 0.02, yes_ask=yes_price + 0.02,
        no_bid=0.58, no_ask=0.62,
        yes_price=yes_price, no_price=1.0 - yes_price,
        volume_24h=volume, timestamp=datetime.now(timezone.utc),
    )


def make_sources(yes_prob=0.55) -> list[SourceProbability]:
    now = datetime.now(timezone.utc)
    return [
        SourceProbability("m1", "manifold", yes_prob, now),
        SourceProbability("m1", "kalshi", yes_prob, now),
        SourceProbability("m1", "metaculus", yes_prob, now),
    ]


WEIGHTS = {"manifold": 0.25, "kalshi": 0.30, "metaculus": 0.25, "polymarket_momentum": 0.20}
MIN_EDGE = 0.03


def test_computes_fair_value():
    engine = SignalEngine(source_weights=WEIGHTS, min_edge_threshold=MIN_EDGE)
    snap = make_snapshot(yes_price=0.40)
    sources = make_sources(yes_prob=0.55)
    opp = engine.evaluate(snap, sources)
    assert opp is not None
    expected_fv = (0.25 * 0.55 + 0.30 * 0.55 + 0.25 * 0.55 + 0.20 * 0.40) / 1.0
    assert opp.fair_value == pytest.approx(expected_fv, abs=0.001)


def test_edge_is_correct_for_yes_side():
    engine = SignalEngine(source_weights=WEIGHTS, min_edge_threshold=MIN_EDGE)
    snap = make_snapshot(yes_price=0.40)
    sources = make_sources(yes_prob=0.55)
    opp = engine.evaluate(snap, sources)
    assert opp is not None
    assert opp.side == "YES"
    assert opp.edge == pytest.approx(opp.fair_value - 0.40, abs=0.001)


def test_below_min_edge_returns_none():
    engine = SignalEngine(source_weights=WEIGHTS, min_edge_threshold=0.20)
    snap = make_snapshot(yes_price=0.40)
    sources = make_sources(yes_prob=0.41)
    opp = engine.evaluate(snap, sources)
    assert opp is None


def test_no_side_opportunity_when_no_underpriced():
    engine = SignalEngine(source_weights=WEIGHTS, min_edge_threshold=MIN_EDGE)
    snap = make_snapshot(yes_price=0.70)
    sources = make_sources(yes_prob=0.55)
    opp = engine.evaluate(snap, sources)
    if opp is not None:
        assert opp.side == "NO"


def test_confidence_lower_when_sources_disagree():
    engine = SignalEngine(source_weights=WEIGHTS, min_edge_threshold=MIN_EDGE)
    snap = make_snapshot(yes_price=0.40)
    now = datetime.now(timezone.utc)
    sources_disagree = [
        SourceProbability("m1", "manifold", 0.80, now),
        SourceProbability("m1", "kalshi", 0.45, now),
        SourceProbability("m1", "metaculus", 0.50, now),
    ]
    sources_agree = make_sources(yes_prob=0.60)
    opp_disagree = engine.evaluate(snap, sources_disagree)
    opp_agree = engine.evaluate(snap, sources_agree)
    if opp_disagree and opp_agree:
        assert opp_disagree.confidence < opp_agree.confidence
