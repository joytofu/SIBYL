import pytest
import respx
import httpx
from datetime import datetime, timezone
from ingester.manifold import ManifoldIngester
from ingester.kalshi import KalshiIngester
from ingester.metaculus import MetaculusIngester
from models import SourceProbability


@pytest.mark.asyncio
@respx.mock
async def test_manifold_fetch():
    respx.get("https://api.manifold.markets/v0/slug/manifold-slug-1").mock(
        return_value=httpx.Response(200, json={"probability": 0.55, "id": "abc"})
    )
    ingester = ManifoldIngester()
    sp = await ingester.fetch_probability(
        polymarket_id="market-1", manifold_slug="manifold-slug-1"
    )
    assert isinstance(sp, SourceProbability)
    assert sp.source == "manifold"
    assert sp.yes_probability == pytest.approx(0.55)
    assert sp.market_id == "market-1"


@pytest.mark.asyncio
@respx.mock
async def test_kalshi_fetch():
    respx.get("https://trading-api.kalshi.com/trade-api/v2/markets/KALSHI-TICKER-1").mock(
        return_value=httpx.Response(
            200,
            json={"market": {"yes_ask": 0.54, "yes_bid": 0.52}},
        )
    )
    ingester = KalshiIngester(api_key="fake", api_secret="fake")
    sp = await ingester.fetch_probability(
        polymarket_id="market-1", kalshi_ticker="KALSHI-TICKER-1"
    )
    assert sp.source == "kalshi"
    assert sp.yes_probability == pytest.approx(0.53)  # mid of 0.52 and 0.54


@pytest.mark.asyncio
@respx.mock
async def test_metaculus_fetch():
    respx.get("https://www.metaculus.com/api2/questions/12345/").mock(
        return_value=httpx.Response(
            200,
            json={"community_prediction": {"full": {"q2": 0.60}}},
        )
    )
    ingester = MetaculusIngester()
    sp = await ingester.fetch_probability(
        polymarket_id="market-1", metaculus_id=12345
    )
    assert sp.source == "metaculus"
    assert sp.yes_probability == pytest.approx(0.60)
