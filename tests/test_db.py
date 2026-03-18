import pytest
import asyncio
import tempfile
import os
from datetime import datetime, timezone
from db import AuditDB
from models import Opportunity, Order


@pytest.fixture
def db_path(tmp_path):
    return str(tmp_path / "test_audit.db")


@pytest.mark.asyncio
async def test_create_schema(db_path):
    db = AuditDB(db_path)
    await db.init()
    # If no error, schema created successfully


@pytest.mark.asyncio
async def test_log_opportunity_skipped(db_path):
    db = AuditDB(db_path)
    await db.init()
    opp = Opportunity(
        type="signal", market_id="m1", side="YES",
        polymarket_price=0.40, fair_value=0.50, edge=0.10,
        confidence=0.80, kelly_fraction=0.083, position_size_usdc=41.5,
        sources=["manifold"],
    )
    await db.log_opportunity(opp, action="skipped", reason="below_threshold")
    rows = await db.get_opportunities(market_id="m1")
    assert len(rows) == 1
    assert rows[0]["action"] == "skipped"
    assert rows[0]["reason"] == "below_threshold"


@pytest.mark.asyncio
async def test_log_order(db_path):
    db = AuditDB(db_path)
    await db.init()
    opp = Opportunity(
        type="arb", market_id="m2", side="NO",
        polymarket_price=0.58, fair_value=0.65, edge=0.07,
        confidence=0.90, kelly_fraction=0.10, position_size_usdc=50.0,
        sources=["kalshi"],
    )
    order = Order(opportunity=opp, status="submitted", auto_executed=True)
    await db.log_order(order, fill_price=0.59, realized_pnl=None)
    rows = await db.get_orders(market_id="m2")
    assert len(rows) == 1
    assert rows[0]["status"] == "submitted"
    assert rows[0]["auto_executed"] == 1
