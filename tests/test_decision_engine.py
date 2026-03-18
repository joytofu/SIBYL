import pytest
import asyncio
from datetime import datetime, timezone
from decision.engine import DecisionEngine
from models import Opportunity, Order


def make_opp(edge=0.10, confidence=0.80, price=0.40, fv=0.50) -> Opportunity:
    return Opportunity(
        type="signal", market_id="m1", side="YES",
        polymarket_price=price, fair_value=fv, edge=edge,
        confidence=confidence, kelly_fraction=0.0, position_size_usdc=0.0,
        sources=["manifold"],
    )


EXEC_CFG = {
    "auto_execute_confidence_threshold": 0.75,
    "auto_execute_max_size_usdc": 50.0,
    "max_single_position_usdc": 200.0,
    "max_total_exposure_usdc": 1000.0,
    "min_edge_threshold": 0.03,
    "approval_timeout_seconds": 0.1,
}
KELLY_CFG = {"max_fraction": 0.25}


@pytest.mark.asyncio
async def test_auto_execute_high_confidence_small_size():
    engine = DecisionEngine(exec_config=EXEC_CFG, kelly_config=KELLY_CFG, bankroll=200.0)
    opp = make_opp(confidence=0.80, edge=0.10, price=0.40, fv=0.50)
    order_queue: asyncio.Queue = asyncio.Queue()
    approval_queue: asyncio.Queue = asyncio.Queue()
    await engine.route(opp, order_queue=order_queue, approval_queue=approval_queue)
    assert not order_queue.empty()
    order: Order = await order_queue.get()
    assert order.auto_executed is True
    # approval_queue should be empty — if routing is wrong, the order ends up there instead
    assert approval_queue.empty()


@pytest.mark.asyncio
async def test_approval_required_low_confidence():
    engine = DecisionEngine(exec_config=EXEC_CFG, kelly_config=KELLY_CFG, bankroll=500.0)
    opp = make_opp(confidence=0.50)
    order_queue: asyncio.Queue = asyncio.Queue()
    approval_queue: asyncio.Queue = asyncio.Queue()
    await engine.route(opp, order_queue=order_queue, approval_queue=approval_queue)
    assert not approval_queue.empty()
    assert order_queue.empty()


@pytest.mark.asyncio
async def test_exposure_limit_rejects():
    engine = DecisionEngine(
        exec_config=EXEC_CFG, kelly_config=KELLY_CFG, bankroll=500.0,
        current_exposure=990.0
    )
    opp = make_opp(confidence=0.80)
    order_queue: asyncio.Queue = asyncio.Queue()
    approval_queue: asyncio.Queue = asyncio.Queue()
    await engine.route(opp, order_queue=order_queue, approval_queue=approval_queue)
    assert order_queue.empty()
    assert approval_queue.empty()


@pytest.mark.asyncio
async def test_kelly_fraction_set_on_opportunity():
    engine = DecisionEngine(exec_config=EXEC_CFG, kelly_config=KELLY_CFG, bankroll=200.0)
    opp = make_opp(confidence=0.80, price=0.40, fv=0.50)
    order_queue: asyncio.Queue = asyncio.Queue()
    approval_queue: asyncio.Queue = asyncio.Queue()
    await engine.route(opp, order_queue=order_queue, approval_queue=approval_queue)
    order: Order = await order_queue.get()
    assert order.opportunity.kelly_fraction > 0
    assert order.opportunity.position_size_usdc > 0
