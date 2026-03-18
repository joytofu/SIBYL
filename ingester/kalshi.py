import httpx
from datetime import datetime, timezone
from models import SourceProbability

KALSHI_BASE = "https://trading-api.kalshi.com/trade-api/v2"


class KalshiIngester:
    def __init__(self, api_key: str, api_secret: str):
        self._headers = {"Authorization": f"Bearer {api_key}"}

    async def fetch_probability(
        self, polymarket_id: str, kalshi_ticker: str
    ) -> SourceProbability:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{KALSHI_BASE}/markets/{kalshi_ticker}",
                headers=self._headers,
            )
            resp.raise_for_status()
            data = resp.json()["market"]
        yes_mid = (data["yes_bid"] + data["yes_ask"]) / 2
        return SourceProbability(
            market_id=polymarket_id,
            source="kalshi",
            yes_probability=yes_mid,
            timestamp=datetime.now(timezone.utc),
        )
