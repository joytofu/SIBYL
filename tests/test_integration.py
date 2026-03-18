import pytest
import asyncio
from datetime import datetime, timezone
from signal_engine.engine import SignalEngine
from arb_scanner.scanner import ArbScanner
from decision.engine import DecisionEngine
from models import PolymarketSnapshot, SourceProbability

WEIGHTS = {"manifold": 0.25, "kalshi": 0.30, "metaculus": 0.25, "polymarket_momentum": 0.20}
EXEC_CFG = {
    "auto_execute_confidence_threshold": 0.75,
    "auto_execute_max_size_usdc": 50.0,
    "max_single_position_usdc": 200.0,
    "max_total_exposure_usdc": 1000.0,
    "min_edge_threshold": 0.03,
    "approval_timeout_seconds": 120,
}
KELLY_CFG = {"max_fraction": 0.25}
ARB_CFG = {"polymarket_fee_rate": 0.02, "kalshi_fee_rate": 0.015, "manifold_fee_rate": 0.00}


@pytest.mark.asyncio
async def test_full_pipeline_signal_to_order():
    """Signal detected -> decision engine -> order queued with correct sizing."""
    signal_engine = SignalEngine(source_weights=WEIGHTS, min_edge_threshold=0.03)
    decision_engine = DecisionEngine(exec_config=EXEC_CFG, kelly_config=KELLY_CFG, bankroll=200.0)

    now = datetime.now(timezone.utc)
    snap = PolymarketSnapshot(
        market_id="m1", question="Q?",
        yes_bid=0.38, yes_ask=0.42,
        no_bid=0.58, no_ask=0.62,
        yes_price=0.40, no_price=0.60,
        volume_24h=20000.0, timestamp=now,
    )
    probs = [
        SourceProbability("m1", "manifold", 0.58, now),
        SourceProbability("m1", "kalshi", 0.57, now),
        SourceProbability("m1", "metaculus", 0.56, now),
    ]

    opp = signal_engine.evaluate(snap, probs)
    assert opp is not None
    assert opp.edge > 0.03
    # Pin confidence to ensure deterministic auto-execute routing
    opp.confidence = 0.90

    order_queue: asyncio.Queue = asyncio.Queue()
    approval_queue: asyncio.Queue = asyncio.Queue()
    await decision_engine.route(opp, order_queue=order_queue, approval_queue=approval_queue)

    # High confidence + small size -> must auto-execute, not go to approval queue
    assert not order_queue.empty(), "Expected auto-execute; order ended up in approval queue or was dropped"
    assert approval_queue.empty(), "Order should not require approval at confidence=0.90"

    order = await order_queue.get()
    assert order.opportunity.position_size_usdc > 0
    assert order.opportunity.kelly_fraction > 0
    assert order.auto_executed is True


@pytest.mark.asyncio
async def test_arb_pipeline():
    """Arb detected -> decision engine routes correctly."""
    arb_scanner = ArbScanner(arb_config=ARB_CFG)
    decision_engine = DecisionEngine(exec_config=EXEC_CFG, kelly_config=KELLY_CFG, bankroll=500.0)

    now = datetime.now(timezone.utc)
    snap = PolymarketSnapshot(
        market_id="m2", question="Q?",
        yes_bid=0.39, yes_ask=0.41,
        no_bid=0.59, no_ask=0.61,
        yes_price=0.40, no_price=0.60,
        volume_24h=10000.0, timestamp=now,
    )
    externals = [SourceProbability("m2", "kalshi", 0.52, now)]

    opps = arb_scanner.scan_cross_market(snap, externals)
    assert len(opps) == 1  # 0.12 > 0.035 threshold

    order_queue: asyncio.Queue = asyncio.Queue()
    approval_queue: asyncio.Queue = asyncio.Queue()
    await decision_engine.route(opps[0], order_queue=order_queue, approval_queue=approval_queue)

    total = order_queue.qsize() + approval_queue.qsize()
    assert total == 1
