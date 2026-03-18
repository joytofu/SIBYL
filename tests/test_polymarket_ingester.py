import pytest
import respx
import httpx
from datetime import datetime, timezone
from ingester.polymarket import PolymarketIngester
from models import PolymarketSnapshot


MOCK_CLOB_RESPONSE = {
    "condition_id": "market-1",
    "question": "Will X happen?",
    "tokens": [
        {"outcome": "Yes", "price": 0.40},
        {"outcome": "No", "price": 0.60},
    ],
    "volume": 15000.0,
    "orderBook": {
        "bids": [{"price": "0.38", "size": "100"}],
        "asks": [{"price": "0.42", "size": "100"}],
    },
}


@pytest.mark.asyncio
@respx.mock
async def test_fetch_snapshot_returns_polymarket_snapshot():
    respx.get("https://clob.polymarket.com/markets/market-1").mock(
        return_value=httpx.Response(200, json=MOCK_CLOB_RESPONSE)
    )
    ingester = PolymarketIngester(api_key="fake", api_secret="fake", passphrase="fake")
    snapshot = await ingester.fetch_snapshot("market-1")
    assert isinstance(snapshot, PolymarketSnapshot)
    assert snapshot.market_id == "market-1"
    assert snapshot.yes_price == pytest.approx(0.40)
    assert snapshot.no_price == pytest.approx(0.60)
    assert snapshot.yes_bid == pytest.approx(0.38)
    assert snapshot.yes_ask == pytest.approx(0.42)


@pytest.mark.asyncio
@respx.mock
async def test_fetch_snapshot_api_error_raises():
    respx.get("https://clob.polymarket.com/markets/market-1").mock(
        return_value=httpx.Response(500)
    )
    ingester = PolymarketIngester(api_key="fake", api_secret="fake", passphrase="fake")
    with pytest.raises(Exception):
        await ingester.fetch_snapshot("market-1")
