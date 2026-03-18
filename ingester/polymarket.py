import httpx
from datetime import datetime, timezone
from models import PolymarketSnapshot

CLOB_BASE = "https://clob.polymarket.com"


class PolymarketIngester:
    def __init__(self, api_key: str, api_secret: str, passphrase: str):
        self._headers = {
            "POLY_API_KEY": api_key,
            "POLY_PASSPHRASE": passphrase,
        }

    async def fetch_snapshot(self, market_id: str) -> PolymarketSnapshot:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{CLOB_BASE}/markets/{market_id}",
                headers=self._headers,
            )
            resp.raise_for_status()
            data = resp.json()

        tokens = {t["outcome"].lower(): t["price"] for t in data["tokens"]}
        order_book = data.get("orderBook", {})
        bids = order_book.get("bids", [])
        asks = order_book.get("asks", [])

        yes_bid = float(bids[0]["price"]) if bids else tokens.get("yes", 0.0)
        yes_ask = float(asks[0]["price"]) if asks else tokens.get("yes", 0.0)
        no_bid = 1.0 - yes_ask
        no_ask = 1.0 - yes_bid

        return PolymarketSnapshot(
            market_id=market_id,
            question=data.get("question", ""),
            yes_bid=yes_bid,
            yes_ask=yes_ask,
            no_bid=no_bid,
            no_ask=no_ask,
            yes_price=(yes_bid + yes_ask) / 2,
            no_price=(no_bid + no_ask) / 2,
            volume_24h=float(data.get("volume", 0.0)),
            timestamp=datetime.now(timezone.utc),
        )
