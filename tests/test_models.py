from datetime import datetime, timezone
from models import PolymarketSnapshot, SourceProbability, Opportunity, Order


def make_snapshot() -> PolymarketSnapshot:
    return PolymarketSnapshot(
        market_id="market-1",
        question="Will X happen?",
        yes_bid=0.38,
        yes_ask=0.42,
        no_bid=0.58,
        no_ask=0.62,
        yes_price=0.40,
        no_price=0.60,
        volume_24h=15000.0,
        timestamp=datetime.now(timezone.utc),
    )


def test_polymarket_snapshot_fields():
    s = make_snapshot()
    assert s.yes_price == 0.40
    assert s.no_price == 0.60
    assert s.market_id == "market-1"


def test_source_probability():
    sp = SourceProbability(
        market_id="market-1",
        source="manifold",
        yes_probability=0.55,
        timestamp=datetime.now(timezone.utc),
    )
    assert sp.source == "manifold"
    assert sp.yes_probability == 0.55


def make_opportunity() -> Opportunity:
    return Opportunity(
        type="signal",
        market_id="market-1",
        side="YES",
        polymarket_price=0.40,
        fair_value=0.50,
        edge=0.10,
        confidence=0.80,
        kelly_fraction=0.083,
        position_size_usdc=41.5,
        sources=["manifold", "kalshi"],
    )


def test_opportunity_fields():
    opp = make_opportunity()
    assert opp.edge == 0.10
    assert opp.type == "signal"
    assert "manifold" in opp.sources


def test_order_statuses():
    opp = make_opportunity()
    order = Order(opportunity=opp, status="pending_approval", auto_executed=False)
    assert order.status == "pending_approval"
    assert not order.auto_executed
