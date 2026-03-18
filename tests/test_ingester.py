import pytest
import asyncio
import respx
import httpx
from ingester.ingester import DataIngester
from ingester.polymarket import PolymarketIngester
from ingester.manifold import ManifoldIngester
from ingester.kalshi import KalshiIngester
from ingester.metaculus import MetaculusIngester

WATCHLIST = [{"polymarket_id": "m1", "question": "Q?", "manifold_id": None, "kalshi_id": None, "metaculus_id": None}]
POLLING_CFG = {
    "polymarket_interval_seconds": 0.05,
    "kalshi_interval_seconds": 0.05,
    "manifold_interval_seconds": 0.05,
    "metaculus_interval_seconds": 0.05,
}


@pytest.mark.asyncio
@respx.mock
async def test_ingester_puts_snapshot_on_queue():
    respx.get("https://clob.polymarket.com/markets/m1").mock(
        return_value=httpx.Response(200, json={
            "condition_id": "m1", "question": "Q?",
            "tokens": [{"outcome": "Yes", "price": 0.40}, {"outcome": "No", "price": 0.60}],
            "volume": 5000.0, "orderBook": {"bids": [{"price": "0.38", "size": "10"}], "asks": [{"price": "0.42", "size": "10"}]},
        })
    )
    raw_queue: asyncio.Queue = asyncio.Queue()
    ingester = DataIngester(
        polymarket_ingester=PolymarketIngester("k", "s", "p"),
        manifold_ingester=ManifoldIngester(),
        kalshi_ingester=KalshiIngester("k", "s"),
        metaculus_ingester=MetaculusIngester(),
        watchlist=WATCHLIST,
        polling_config=POLLING_CFG,
        raw_queue=raw_queue,
    )
    try:
        await asyncio.wait_for(ingester.run(), timeout=0.2)
    except asyncio.TimeoutError:
        pass
    assert not raw_queue.empty()
    msg_type, data = raw_queue.get_nowait()
    assert msg_type == "polymarket_snapshot"
    assert data.market_id == "m1"
