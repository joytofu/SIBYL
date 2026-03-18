import pytest
from execution.position_store import PositionStore
from models import Opportunity, Order


def make_order(market_id="m1", size=50.0) -> Order:
    opp = Opportunity(
        type="signal", market_id=market_id, side="YES",
        polymarket_price=0.40, fair_value=0.50, edge=0.10,
        confidence=0.80, kelly_fraction=0.10, position_size_usdc=size,
        sources=["manifold"],
    )
    return Order(opportunity=opp, status="submitted", auto_executed=True)


@pytest.mark.asyncio
async def test_open_position(tmp_path):
    store = PositionStore(str(tmp_path / "positions.db"))
    await store.init()
    order = make_order()
    pos_id = await store.open_position(order, entry_price=0.41)
    assert pos_id > 0


@pytest.mark.asyncio
async def test_total_exposure(tmp_path):
    store = PositionStore(str(tmp_path / "positions.db"))
    await store.init()
    await store.open_position(make_order(market_id="m1", size=50.0), entry_price=0.41)
    await store.open_position(make_order(market_id="m2", size=75.0), entry_price=0.42)
    exposure = await store.total_open_exposure()
    assert exposure == pytest.approx(125.0)


@pytest.mark.asyncio
async def test_close_position(tmp_path):
    store = PositionStore(str(tmp_path / "positions.db"))
    await store.init()
    pos_id = await store.open_position(make_order(), entry_price=0.41)
    await store.close_position(pos_id, exit_price=0.55, exit_reason="profit_target")
    exposure = await store.total_open_exposure()
    assert exposure == pytest.approx(0.0)


@pytest.mark.asyncio
async def test_open_positions_list(tmp_path):
    store = PositionStore(str(tmp_path / "positions.db"))
    await store.init()
    await store.open_position(make_order(market_id="m1"), entry_price=0.40)
    await store.open_position(make_order(market_id="m2"), entry_price=0.42)
    positions = await store.get_open_positions()
    assert len(positions) == 2
