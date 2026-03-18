import pytest
import respx
import httpx
from datetime import datetime, timezone
from execution.engine import ExecutionEngine
from execution.position_store import PositionStore
from models import Opportunity, Order, PolymarketSnapshot


def make_order(size=40.0) -> Order:
    opp = Opportunity(
        type="signal", market_id="m1", side="YES",
        polymarket_price=0.40, fair_value=0.50, edge=0.10,
        confidence=0.80, kelly_fraction=0.10, position_size_usdc=size,
        sources=["manifold"],
    )
    return Order(opportunity=opp, status="pending_approval", auto_executed=True)


def make_snapshot(yes_price: float) -> PolymarketSnapshot:
    return PolymarketSnapshot(
        market_id="m1", question="Q?",
        yes_bid=yes_price - 0.01, yes_ask=yes_price + 0.01,
        no_bid=0.0, no_ask=0.0,
        yes_price=yes_price, no_price=1 - yes_price,
        volume_24h=10000.0, timestamp=datetime.now(timezone.utc),
    )


EXIT_CFG = {"profit_threshold": 0.80, "stop_loss_pct": 0.50}


@pytest.mark.asyncio
async def test_evaluate_exit_profit_target(tmp_path):
    store = PositionStore(str(tmp_path / "pos.db"))
    await store.init()
    engine = ExecutionEngine(
        api_key="fake", api_secret="fake", passphrase="fake",
        position_store=store, exit_config=EXIT_CFG,
    )
    order = make_order()
    pos_id = await store.open_position(order, entry_price=0.40)
    # Max gain from 0.40 to 1.0 is 0.60; 80% of that = 0.48
    # Current price 0.92: gain = 0.52 >= 0.48 -> profit_target
    snap = make_snapshot(yes_price=0.92)
    exit_reason = engine.check_exit_condition(
        position={"id": pos_id, "side": "YES", "entry_price": 0.40, "size_usdc": 40.0},
        snapshot=snap,
    )
    assert exit_reason == "profit_target"


@pytest.mark.asyncio
async def test_evaluate_exit_stop_loss(tmp_path):
    store = PositionStore(str(tmp_path / "pos.db"))
    await store.init()
    engine = ExecutionEngine(
        api_key="fake", api_secret="fake", passphrase="fake",
        position_store=store, exit_config=EXIT_CFG,
    )
    order = make_order()
    await store.open_position(order, entry_price=0.40)
    # loss_pct = (0.40 - 0.18) / 0.40 = 0.55 >= 0.50 -> stop_loss
    snap = make_snapshot(yes_price=0.18)
    exit_reason = engine.check_exit_condition(
        position={"id": 1, "side": "YES", "entry_price": 0.40, "size_usdc": 40.0},
        snapshot=snap,
    )
    assert exit_reason == "stop_loss"


def test_no_exit_when_within_thresholds():
    store = PositionStore(":memory:")
    engine = ExecutionEngine(
        api_key="fake", api_secret="fake", passphrase="fake",
        position_store=store, exit_config=EXIT_CFG,
    )
    snap = make_snapshot(yes_price=0.50)
    exit_reason = engine.check_exit_condition(
        position={"id": 1, "side": "YES", "entry_price": 0.40, "size_usdc": 40.0},
        snapshot=snap,
    )
    assert exit_reason is None
